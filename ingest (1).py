#This code connects to the Binance WebSocket stream and listens in real time to live crypto trades (BTC, ETH, BNB, SOL, XRP).
#Every incoming trade message is parsed, cleaned, and converted into a structured JSON event (symbol, price, quantity, timestamps, etc.).
#Each trade event is sent into Kafka (topic: binance.trades.raw) using a Kafka Producer for downstream big-data processing.
#The script enforces rate limits and logs messages-per-second statistics, tracking real-time ingestion performance.
#It automatically stops after a configured duration and safely closes the WebSocket and Kafka producer.

import json
import time
import logging
import websocket
from kafka import KafkaProducer

# ----------------------------
# Configuration
# ----------------------------

SYMBOLS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT"]
KAFKA_BOOTSTRAP_SERVERS = "localhost:9092"
KAFKA_TOPIC = "binance.trades.raw"

RUN_DURATION_SECONDS = 3000 * 60    # 30 minutes
MAX_MESSAGES_PER_SECOND = 5
RECONNECT_DELAY = 5               # seconds delay before reconnecting

# ----------------------------
# Logging Setup
# ----------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

# ----------------------------
# Kafka Producer
# ----------------------------

producer = KafkaProducer(
    bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
    value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    key_serializer=lambda k: k.encode("utf-8"),
)

# ----------------------------
# Global Stats & Flags
# ----------------------------

START_TIME = time.time()

CURRENT_SECOND = int(time.time())
MESSAGES_THIS_SECOND = 0

TOTAL_MESSAGES_SENT = 0
MAX_MPS = 0

# Flag — tells main loop whether shutdown was intended
INTENTIONAL_SHUTDOWN = False


# ----------------------------
# WebSocket Callbacks
# ----------------------------

def on_message(ws, message: str):
    global START_TIME, CURRENT_SECOND, MESSAGES_THIS_SECOND
    global TOTAL_MESSAGES_SENT, MAX_MPS, INTENTIONAL_SHUTDOWN

    # STOP WHEN TIME IS FINISHED — DO NOT RECONNECT
    if time.time() - START_TIME > RUN_DURATION_SECONDS:
        logging.info("Run duration reached. Shutting down gracefully.")
        INTENTIONAL_SHUTDOWN = True
        ws.close()
        producer.flush()
        producer.close()
        return

    # Track messages per second
    now_sec = int(time.time())
    if now_sec != CURRENT_SECOND:
        avg_mps = TOTAL_MESSAGES_SENT / max(1, (now_sec - int(START_TIME)))
        logging.info(
            f"[STATS] MPS={MESSAGES_THIS_SECOND} | MAX_MPS={MAX_MPS} "
            f"| AVG={avg_mps:.2f} | TOTAL={TOTAL_MESSAGES_SENT}"
        )
        CURRENT_SECOND = now_sec
        MESSAGES_THIS_SECOND = 0

    MESSAGES_THIS_SECOND += 1
    TOTAL_MESSAGES_SENT += 1
    MAX_MPS = max(MAX_MPS, MESSAGES_THIS_SECOND)

    # Throttling
    if MAX_MESSAGES_PER_SECOND and MESSAGES_THIS_SECOND > MAX_MESSAGES_PER_SECOND:
        return  # skip sending when above limit

    try:
        msg = json.loads(message)
        data = msg.get("data", msg)

        event = {
            "event_type": data.get("e"),
            "event_time": data.get("E"),
            "trade_time": data.get("T"),
            "symbol": data.get("s"),
            "price": float(data.get("p", 0.0)),
            "quantity": float(data.get("q", 0.0)),
            "is_buyer_maker": data.get("m"),
            "trade_id": data.get("t"),
        }

        producer.send(KAFKA_TOPIC, key=event["symbol"], value=event)

        logging.info(
            f"Sent trade | {event['symbol']} | price={event['price']:.2f} "
            f"qty={event['quantity']:.6f}"
        )

    except Exception as e:
        logging.exception(f"Error processing message: {e}")


def on_error(ws, error):
    logging.error(f"[WebSocket ERROR] {error}")


def on_close(ws, status, msg):
    logging.warning(f"[WebSocket CLOSED] status={status}, msg={msg}")


def on_open(ws):
    logging.info("[WebSocket CONNECTED]")


# ----------------------------
# WebSocket Starter
# ----------------------------

def start_websocket():
    stream = "/".join(f"{s.lower()}@trade" for s in SYMBOLS)
    url = f"wss://stream.binance.com:9443/stream?streams={stream}"

    logging.info(f"Connecting to WebSocket: {url}")

    ws = websocket.WebSocketApp(
        url,
        on_message=on_message,
        on_error=on_error,
        on_close=on_close,
        on_open=on_open,
    )
    return ws


# ----------------------------
# Main Loop — Only reconnect on unintentional errors
# ----------------------------

if __name__ == "__main__":

    while True:

        # Reset before each connection attempt
        INTENTIONAL_SHUTDOWN = False

        ws = start_websocket()

        try:
            ws.run_forever(
                ping_interval=20,
                ping_timeout=10
            )
        except Exception as e:
            logging.error(f"[FATAL] WebSocket crashed: {e}")

        # STOP when the script reached its final duration
        if INTENTIONAL_SHUTDOWN:
            logging.info("Ingestion complete. Exiting without reconnect.")
            break

        # Otherwise reconnect after delay
        logging.info(f"Disconnected unexpectedly. Reconnecting in {RECONNECT_DELAY} seconds...")
        time.sleep(RECONNECT_DELAY)

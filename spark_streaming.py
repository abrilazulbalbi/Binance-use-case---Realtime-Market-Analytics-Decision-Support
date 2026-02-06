"""
THIS .PY FILE IS USED FOR STREAMING BEFORE EACH BLOCK AN EXPLANATION HAS BEEN INCLUDED TO EXPLAIN HOW IT WORKS
============================================================
1) Imports
- SparkSession: entry point for Spark
- Functions: parsing JSON + converting epoch(ms) -> timestamp
- Types: explicit schema for incoming Binance trade messages
- os: allows configurable base directory via environment variables
============================================================
"""
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, from_json, to_timestamp, from_unixtime
from pyspark.sql.types import StructType, StructField, StringType, DoubleType, BooleanType, LongType
import os


"""
============================================================
2) Spark Session Initialization
- Creates the Spark session for running Structured Streaming
- Adds the Kafka connector via spark.jars.packages
- Sets log level to WARN to reduce console noise with maany messages
============================================================
"""
spark = (
    SparkSession.builder
    .appName("Binance-Trade-Ingestion-Kafka-to-Parquet")
    .config("spark.jars.packages", "org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0")
    .getOrCreate()
)

spark.sparkContext.setLogLevel("WARN")
print("Spark Ready")


"""
============================================================
3) Kafka + Storage Configuration
- Kafka bootstrap server: where Spark connects to consume messages
- Topic: raw Binance trades published by the WebSocket/Kafka producer
- Parquet path: silver layer storage for analytics
- Checkpoint path: required for fault tolerance + exactly-once like seen in class
============================================================
"""
KAFKA_BOOTSTRAP = "localhost:9092"
TOPIC = "binance.trades.raw"

BASE_DIR = os.getenv("BASE_DIR", "/home/osbdet/notebooks/Group Project II")
PARQUET_PATH = f"{BASE_DIR}/binance_parquet/trades_silver"
CHECKPOINT_PATH = f"{BASE_DIR}/binance_parquet/checkpoints/trades_silver"


"""
============================================================
4) Input Schema (JSON)
- Defines the structure of each incoming Kafka message (JSON)
- Using an explicit schema avoids costly schema inference and errors in the future
- We have a document explaining each field and how we define it
- price/quantity use DoubleType to avoid float precision issues
- event_time and trade_time are epoch milliseconds (ms)
============================================================
"""
schema = StructType([
    StructField("event_type", StringType()),
    StructField("event_time", LongType()),   # ms
    StructField("trade_time", LongType()),   # ms
    StructField("symbol", StringType()),
    StructField("price", DoubleType()),
    StructField("quantity", DoubleType()),
    StructField("is_buyer_maker", BooleanType()),
    StructField("trade_id", LongType())
])


"""
============================================================
5) Read Streaming Data from Kafka
- Creates a streaming DataFrame from the Kafka topic
- startingOffsets="latest" is safer for continuous streaming ingestion, we could use "earliest" only for replay/backfill
- failOnDataLoss=false avoids stopping if offsets are missing
============================================================
"""
raw_stream = (
    spark.readStream
    .format("kafka")
    .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP)
    .option("subscribe", TOPIC)
    .option("startingOffsets", "latest")
    .option("failOnDataLoss", "false")
    .load()
)


"""
============================================================
6) Parse Kafka value (binary) -> JSON -> Structured Columns
- Kafka messages arrive with 'value' as binary
- We cast to string and parse using from_json + the schema
- We also create event-time timestamp columns:
  event_ts and trade_ts (converted from epoch milliseconds)
============================================================
"""
json_stream = raw_stream.select(col("value").cast("string").alias("json_str"))

parsed_stream = (
    json_stream
    .select(from_json(col("json_str"), schema).alias("data"))
    .select("data.*")
    .withColumn("event_ts", to_timestamp(from_unixtime(col("event_time")/1000)))
    .withColumn("trade_ts", to_timestamp(from_unixtime(col("trade_time")/1000)))
)


"""
============================================================
7) Write Stream to Parquet (Silver Layer)
- Writes streaming output in append mode
- Parquet is columnar and compressed, efficient for analytics queries
- checkpointLocation ensures fault tolerance and recovery
- trigger defines a 30-second micro-batch interval
============================================================
"""
query = (
    parsed_stream.writeStream
    .format("parquet")
    .option("path", PARQUET_PATH)
    .option("checkpointLocation", CHECKPOINT_PATH)
    .trigger(processingTime="30 seconds")
    .outputMode("append")
    .start()
)

print("Streaming ingestion started.")


"""
============================================================
8) Keep the Streaming Job Running
- awaitTermination blocks this script so the streaming query
  continues running until you manually stop it (Ctrl+C) or query.stop()
============================================================
"""
query.awaitTermination()

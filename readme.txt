Section A----------------------------------------------Setup Commands-----------------------------------------------------------------------------

1. #####To copy the files to your environment############################
Create a folder in the root called "Group Project II" and paste the files inside it
#########################################################################


###run the below in Python IPKernel console --> Shift+Enter############
2.#####you will run this command only one time##########################
!python3 -m venv myenv     
!source myenv/bin/activate
!myenv/bin/pip install websocket-client
!myenv/bin/pip install kafka-python
!myenv/bin/pip install streamlit
!myenv/bin/pip install pyspark
!myenv/bin/pip install streamlit-autorefresh
!myenv/bin/pip install matplotlib
!myenv/bin/pip install numpy
#######################################################################

3.####you run this command everytime you need to activate the virtual environment###########
!source myenv/bin/activate  #we will run this every time we want to use the virtual envir.
###########################################################################################

4.****Configure port forwarding********
| Name      | Protocol | Host IP   | Host Port | Guest IP  | Guest Port |
| --------- | -------- | --------- | --------- | --------- | ---------- |
| Streamlit | TCP      | 127.0.0.1 | 8501      | 10.0.2.15 | 8501       |

Section B-----------------------------------------Train the solution first time----------------------------------------------------------------------------------

1. Execute steps 0,1,2 from section C below 

2. Please keep the Ingestion and Streaming Service running for at least 20 - 25 mins so that you have enough Parquet files to train the Mlib model

after 20 - 20 5 mins please go to the notebook "spark_processing_train_btc.ipynb" and run it once. Make sure that all sections have executed with no errors and you can see the model accuracy 

3. Stop all the services if you will not continue running the solution otherise go to step 3 , 4 in Section C 

Section C-----------------------------------------How to run the solution------------------------------------------------------------------------------------------------------
0. Run the below command in the Bash Terminal to delete all the previous Kafka records and create a new partition for Binance with retention policy

kafka-topics.sh --bootstrap-server localhost:9092 --delete --topic binance.trades.raw

kafka-topics.sh --bootstrap-server localhost:9092 \
  --create \
  --topic binance.trades.raw \
  --partitions 3 \
  --replication-factor 1

kafka-configs.sh --bootstrap-server localhost:9092 \
  --alter --topic binance.trades.raw \
  --add-config retention.ms=600000

1. In the Python Console run the below command to start the ingestion service. Make sure to configure for how many minutes you need the service via setting the parameter: RUN_DURATION_SECONDS in the ingest.py file

!myenv/bin/python ingest.py 

2. Go to the Jupyter Notebook "spark_streaming.ipynb" and click on "Run All Cells" in the Menu --> Run

This will run the service for ever

3. Go to the Jupyter Notebook "Run Processing.ipynb" and click on "Run All Cells" in the Menu --> Run

This notebook will be executing the notebook "Run Processing.ipynb" for ever. You can configure the sleep time in the Notebook which is set on 30 seconds for now

4. Go to Python Console and run the below command which will compile the StreamLit dashboard. Once you open the dashboard it will be doing auto refresh every 30 seconds

!myenv/bin/streamlit run streamlit_app_simple.py
-------------------------------------------------------How to stop the solution------------------------------------------------------------------------------------------------------
1. Go to Python Console where did you executed the "ingest.py" file and click in "Interrupt Kernel" in the Menu --> Kernel

2. Go to the Jupyter Notebook "spark_streaming.ipynb" and click on "Interrupt Kernel" in the Menu --> Kernel

3. Go to the Jupyter Notebook "Run Processing.ipynb" and click on "Interrupt Kernel" in the Menu --> Kernel

-------------------------------------------------------Handy Commands-----------------------------------------------------------------------------

*Start KAFKA Server

######To run the ingestion procedure-->Python Console################
!myenv/bin/python ingest.py 
####################################################

#########Tun run the serving function-->Python Console###############
!myenv/bin/streamlit run streamlit_app_simple.py
####################################################


############################Run the below in the bash terminal##############################

##############run the below to check the saved records in KAFKA#############################
kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 \
  --topic binance.trades.raw \
  --from-beginning
##############################################################################################

###########To Count number of records in Kafka#############################################################################################
kafka-run-class.sh org.apache.kafka.tools.GetOffsetShell     --bootstrap-server localhost:9092     --topic binance.trades.raw     --time -1
############################################################################################################################################

############run the below to delete all records in KAFKA###################################
kafka-topics.sh --bootstrap-server localhost:9092 --delete --topic binance.trades.raw
###########################################################################################


/home/osbdet/notebooks/Group\ Project\ II/myenv/bin/spark-submit \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0 \
  spark_streaming.py


/home/osbdet/notebooks/Group\ Project\ II/myenv/bin/spark-submit \
  --packages graphframes:graphframes:0.8.3-spark3.5-s_2.12 \
  spark_processing.py

-----------------------------------------------------------------------------------------------------------------------------------------------------


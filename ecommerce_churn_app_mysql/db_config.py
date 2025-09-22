import mysql.connector

def get_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="nish@2002",
        database="ecom_churn"
    )
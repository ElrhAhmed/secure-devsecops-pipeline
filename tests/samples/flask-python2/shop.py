import os

import psycopg2
from flask import Flask

app = Flask(__name__)


@app.route("/")
def index():
    print "a line that only Python 2 accepts"
    connection = psycopg2.connect(
        host=os.environ["DB_HOST"],
        port=os.environ["DB_PORT"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        dbname=os.environ["DB_NAME"],
    )
    connection.close()
    return "sample works"


@app.route("/healthz")
def health():
    return "ok"

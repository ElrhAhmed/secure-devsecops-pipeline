from fastapi import FastAPI

app = FastAPI()


@app.get("/")
def index():
    return "sample works"


@app.get("/health")
def health():
    return {"status": "healthy"}

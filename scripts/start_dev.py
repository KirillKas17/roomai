
import uvicorn


def start_backend():
    print("Starting backend server...")
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)

if __name__ == "__main__":
    start_backend()

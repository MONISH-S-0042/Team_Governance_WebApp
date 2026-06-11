import threading
import time
import socket
import traceback
import webbrowser
import uvicorn


def run_server():
    try:
        from main import app

        uvicorn.run(
            app,
            host="127.0.0.1",
            port=8000,
            reload=False
        )

    except Exception:
        print("\nSERVER FAILED\n")
        traceback.print_exc()


def wait_for_server(
    host="127.0.0.1",
    port=8000,
    timeout=30
):
    start = time.time()

    while (
        time.time() - start
        < timeout
    ):
        try:
            with socket.create_connection(
                (host, port),
                timeout=1
            ):
                return True

        except OSError:
            time.sleep(0.5)

    return False


threading.Thread(
    target=run_server,
    daemon=True
).start()

print("Starting Team Governance server...")

if wait_for_server():

    print("Server started.")
    webbrowser.open(
        "http://127.0.0.1:8000"
    )

else:
    print(
        "\nERROR: Server did not start."
    )

input("\nPress Enter to close...")
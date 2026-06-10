import threading
import time
import socket
import traceback
import webview

try:
    from main import app
except Exception:
    print("\nFAILED TO IMPORT MAIN\n")
    traceback.print_exc()
    input("\nPress Enter to close...")
    raise


def run_server():
    try:
        import uvicorn

        uvicorn.run(
            app,
            host="127.0.0.1",
            port=8000,
            reload=False
        )

    except Exception:
        print("\nSERVER START FAILED\n")
        traceback.print_exc()
        input("\nPress Enter to close...")


def wait_for_server(
    host="127.0.0.1",
    port=8000,
    timeout=20
):
    start = time.time()

    while time.time() - start < timeout:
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

server_ready = wait_for_server()

if server_ready:
    webview.create_window(
        title="Team Governance",
        url="http://127.0.0.1:8000",
        width=1400,
        height=900
    )

    webview.start()

else:
    print("\nSERVER DID NOT START\n")
    input("\nPress Enter to close...")
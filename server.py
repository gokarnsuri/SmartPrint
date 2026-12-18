
import os, socket
import subprocess
import tempfile

HOST = os.environ["RAW_HOST"]
PORT = 9100
ALLOWED_IP = os.environ["RAW_CLIENT"]
PRINTER = os.getenv("PRINT_QUEUE", "Canon2900")
MAX_SIZE = 100 * 1024 * 1024

with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(5)

    print("SmartPrint server running on port 9100", flush=True)

    while True:
        conn, addr = server.accept()

        with conn:
            if addr[0] != ALLOWED_IP:
                print("Rejected:", addr[0])
                continue

            print("Connected:", addr[0], flush=True)
            conn.settimeout(60)

            try:
                with tempfile.TemporaryFile() as document:
                    total = 0

                    while True:
                        data = conn.recv(65536)
                        if not data:
                            break

                        total += len(data)

                        if total > MAX_SIZE:
                            raise ValueError("Print job too large")

                        document.write(data)

                    if total:
                        document.seek(0)
                        subprocess.run(
                            ["lp", "-d", PRINTER],
                            stdin=document,
                            check=True
                        )
                        print("Print job submitted:", total, "bytes",
                              flush=True)

            except Exception as error:
                print("Error:", error, flush=True)

from PySide6.QtNetwork import QLocalServer, QLocalSocket


def ensure_single_instance(server_name: str):
    sock = QLocalSocket()
    sock.connectToServer(server_name)

    if sock.waitForConnected(150):
        sock.write(b"activate")
        sock.flush()
        sock.waitForBytesWritten(150)
        sock.disconnectFromServer()
        sock.close()
        return False, None

    server = QLocalServer()
    if not server.listen(server_name):
        QLocalServer.removeServer(server_name)
        if not server.listen(server_name):
            return False, None

    return True, server

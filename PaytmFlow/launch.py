"""Launch or reopen this local demo from the Start Flow shortcut."""
import socket, threading, webbrowser
from app import app, PORT, ORIGIN, serve
def main():
    with socket.socket() as check:
        if check.connect_ex(('127.0.0.1', PORT)) == 0:
            print('Local port already active. Opening',ORIGIN)
            webbrowser.open(ORIGIN)
            return
    print('Paytm Flow is running at',ORIGIN,'  |  Leave this window open. Ctrl+C to stop.',flush=True)
    threading.Timer(1.25,webbrowser.open,args=(ORIGIN,)).start()
    serve(app,host='127.0.0.1',port=PORT,threads=4,max_request_body_size=12*1024**2)
if __name__=='__main__':main()

import os
import socket
from dotenv import load_dotenv
from app import create_app

load_dotenv()

app = create_app()

if __name__ == '__main__':
    # Safe defaults: only this computer can connect, and the interactive debugger is never
    # exposed to the network. To try PawPal on your phone, run:  HOST=0.0.0.0 python run.py
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', 5001))
    debug = os.environ.get('FLASK_DEBUG', '0').lower() in ('1', 'true', 'yes')
    on_network = host not in ('127.0.0.1', 'localhost', '::1')

    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        local_ip = '127.0.0.1'

    print(f"\n✅ PawPal running:\n   • This computer:  http://localhost:{port}\n   • Instant demo:   http://localhost:{port}/demo")
    if on_network:
        print(f"   • Phone on Wi-Fi: http://{local_ip}:{port}")
        if debug:
            print("   (debug mode: auto-reload on, interactive debugger OFF because the app is reachable on your network)")
    else:
        print("   • To open it on your phone: HOST=0.0.0.0 python run.py")
    print()
    # use_debugger=False when on the network: the Werkzeug debugger allows running code.
    app.run(debug=debug, host=host, port=port, use_debugger=debug and not on_network)

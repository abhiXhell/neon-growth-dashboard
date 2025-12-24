"""
Launcher script for the NeonGrowth Dashboard.
Opens the web application automatically with enlarged UI (150% zoom).
"""
import webbrowser
import time
import threading
from main import app

def open_browser():
    """Open browser after a slight delay to ensure server is ready"""
    time.sleep(1.5)
    webbrowser.open('http://127.0.0.1:5000?scale=1.5')

if __name__ == '__main__':
    # Start browser opener in background
    threading.Thread(target=open_browser, daemon=True).start()
    
    # Start Flask app
    print("🌱 Starting NeonGrowth Dashboard...")
    print("🚀 Opening browser with enlarged UI...")
    app.run(debug=True, use_reloader=False)

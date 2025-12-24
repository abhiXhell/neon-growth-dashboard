import random
import time
import os
import json
import csv
import io
import requests
from flask import Flask, jsonify, request, make_response
from ai_service import get_chat_response
from dotenv import load_dotenv
import subprocess

load_dotenv()

app = Flask(__name__)

# Google Sheets Configuration
SHEET_ID = '1Tb5_AMiqZQUDHSDy50Mg5MW5tRj1Utx7NDI_YU3RYeA'
SHEET_CSV_URL = f'https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv'

def fetch_environment_data():
    """Fetches the latest temperature and humidity from the Google Sheet."""
    print("Fetching environment data from Google Sheets...")
    try:
        response = requests.get(SHEET_CSV_URL, timeout=5) # Added 5s timeout
        response.raise_for_status()
        
        # Parse CSV
        csv_data = response.content.decode('utf-8')
        reader = csv.DictReader(io.StringIO(csv_data))
        
        # Get all rows
        rows = list(reader)
        
        if not rows:
            print("No rows found in sheet.")
            return {"temp": 24.0, "humidity": 60.0}
            
        # Get the last row (latest data)
        latest_row = rows[-1]
        
        # Extract Temp and Humidity (Column names are: TEMP (Celsius), HUMIDITY(%))
        temp = float(latest_row.get('TEMP (Celsius)', 24.0))
        humidity = float(latest_row.get('HUMIDITY(%)', 60.0))
        
        print(f"Fetched data: Temp={temp}, Humidity={humidity}")
        return {"temp": temp, "humidity": humidity}
        
    except Exception as e:
        print(f"Error fetching sheet data: {e}")
        return {"temp": 24.0, "humidity": 60.0} # Fallback

def generate_mock_data():
    data = []
    # Fetch real environment data
    env_data = fetch_environment_data()
    
    # 3 Cameras
    for cam_id in range(1, 4):
        plants = []
        # 8 Plants per camera
        for plant_id in range(1, 9):
            plant = {
                "id": f"P-{cam_id}-{plant_id}",
                "height": round(random.uniform(10.0, 35.0), 1),
                "max_height": 40.0, 
                "species": "Lettuce", # Fixed to Lettuce
                "status": random.choice(["Optimal", "Good", "Attention"])
            }
            plants.append(plant)
        
        # Add env data to each camera for legacy support if needed, but we'll use global env in UI
        data.append({
            "id": cam_id,
            "temp": env_data['temp'],
            "humidity": env_data['humidity'],
            "plants": plants
        })
    return data

current_data = generate_mock_data()

@app.route('/')
def index():
    response = make_response(FRONTEND_TEMPLATE)
    response.headers['Content-Type'] = 'text/html'
    return response

@app.route('/api/data')
def get_data():
    global current_data
    # Re-fetch environment data on every call to keep it live
    env_data = fetch_environment_data()
    
    # Update current_data with new env values, but keep plant data (unless refreshed elsewhere)
    # Ideally, plant data persists until 'monitor' runs, but env data is live.
    # Since current_data is mock + live mix, let's just update the env fields.
    for cam in current_data:
        cam['temp'] = env_data['temp']
        cam['humidity'] = env_data['humidity']
        
    return jsonify({
        "cameras": current_data,
        "environment": env_data
    })

@app.route('/api/plant-entry', methods=['POST'])
def plant_entry():
    global current_data
    try:
        data = request.json
        plant_name = data.get('name', '')
        # Default to camera-1 if not specified, 1-indexed
        camera_id = data.get('camera_id', 1) 
        height_inches = data.get('height_inches', 0)
        height_cm = round(height_inches * 2.54, 1)
        
        if plant_name.startswith("Plant "):
            try:
                # E.g. "Plant 1", "Plant 2" -> idx 0, 1
                idx = int(plant_name.split(" ")[1]) - 1
                
                # Find the correct camera in current_data (index = camera_id - 1)
                cam_idx = camera_id - 1
                
                if 0 <= cam_idx < len(current_data):
                    if 0 <= idx < len(current_data[cam_idx]['plants']):
                        current_data[cam_idx]['plants'][idx]['height'] = height_cm
                        current_data[cam_idx]['plants'][idx]['status'] = "Optimal"
            except:
                pass
                
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/monitor_status')
def monitor_status():
    try:
        if os.path.exists("monitor_status.json"):
            with open("monitor_status.json", 'r') as f:
                return jsonify(json.load(f))
    except:
        pass
    return jsonify({"status": "Idle"})

@app.route('/api/run_monitor', methods=['POST'])
def run_monitor():
    try:
        # Reset status
        with open("monitor_status.json", 'w') as f:
            json.dump({"status": "Starting...", "timestamp": time.time()}, f)
            
        env = os.environ.copy()
        env["API_PORT"] = os.environ.get("PORT", "5000")
        subprocess.Popen(['python', 'plant_monitor.py'], cwd=os.path.dirname(__file__), env=env)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/chat', methods=['POST'])
def chat():
    user_msg = request.json.get('message', '')
    try:
        response = get_chat_response(user_msg, current_data)
    except Exception:
        response = "System: AI service is currently unavailable."
    return jsonify({"response": response})

FRONTEND_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>EcoSense Dashboard</title>
    <script src="https://unpkg.com/react@18/umd/react.development.js"></script>
    <script src="https://unpkg.com/react-dom@18/umd/react-dom.development.js"></script>
    <script src="https://unpkg.com/@babel/standalone/babel.min.js"></script>
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="https://unpkg.com/@phosphor-icons/web"></script>
    <style>
        body { background-color: #0B0C15; color: #E2E8F0; font-family: 'Inter', sans-serif; }
        ::-webkit-scrollbar { width: 6px; }
        ::-webkit-scrollbar-track { background: #0B0C15; }
        ::-webkit-scrollbar-thumb { background: #2D3748; border-radius: 3px; }
        .glass { background: #13141F; border: 1px solid #1F2937; }
        .accent-blue { color: #3B82F6; }
        .btn-primary { background: #3B82F6; color: white; }
        .progress-bar-bg { background: #1F2937; }
        .progress-bar-fill { background: #3B82F6; }
        @keyframes slide-down {
            from { transform: translateY(-100%); opacity: 0; }
            to { transform: translateY(0); opacity: 1; }
        }
        .animate-slide-down { animation: slide-down 0.5s ease-out forwards; }
    </style>
</head>
<body>
    <div id="root"></div>
    <script type="text/babel">
    const { useState, useEffect, useRef } = React;
    
    const Icon = ({ name, size=20, weight="regular", className="" }) => {
        const weightClass = weight === "regular" ? "" : `ph-${weight}`;
        return <i className={`ph ph-${name} ${weightClass} ${className}`} style={{fontSize: size}}></i>;
    };

    function MetricCard({ title, value, icon, subIcon, subColor }) {
        return (
            <div className="glass rounded-2xl p-6 flex items-center justify-between">
                <div>
                    <p className="text-gray-400 text-xs font-bold tracking-wider uppercase mb-1">{title}</p>
                    <h3 className="text-3xl font-bold text-white">{value}</h3>
                </div>
                <div className={`w-12 h-12 rounded-xl flex items-center justify-center ${subColor || 'bg-gray-800'}`}>
                    <Icon name={icon} size={24} className="text-white" />
                </div>
            </div>
        );
    }

    function CameraCard({ cam, onClick }) {
        return (
            <div className="glass rounded-2xl p-8 hover:border-blue-500 transition-colors cursor-pointer" onClick={() => onClick(cam)}>
                <div className="flex justify-between items-start mb-6">
                    <div className="flex items-center gap-4">
                        <div className="w-14 h-14 rounded-full bg-blue-900/30 flex items-center justify-center text-blue-400">
                            <Icon name="video-camera" weight="fill" size={28} />
                        </div>
                        <div>
                            <h4 className="font-bold text-white text-xl">Camera {String(cam.id).padStart(2, '0')}</h4>
                            <div className="flex items-center gap-2 mt-1">
                                <div className="w-2.5 h-2.5 rounded-full bg-green-500 shadow-[0_0_8px_rgba(34,197,94,0.6)]"></div>
                                <span className="text-sm text-green-500 font-bold tracking-wide">LIVE FEED</span>
                            </div>
                        </div>
                    </div>
                    <Icon name="dots-three-vertical" className="text-gray-500" size={24} />
                </div>

                <div className="flex gap-8 mb-8">
                    <div className="flex items-center gap-3">
                         <span className="text-gray-400 text-base">Species:</span>
                         <span className="font-bold text-white text-base">Lettuce</span>
                    </div>
                </div>

                <div className="space-y-4">
                    {cam.plants.map(p => (
                        <div key={p.id}>
                            <div className="flex justify-between text-sm mb-1.5">
                                <span className="text-gray-400">{p.id}</span>
                                <span className="text-white font-bold text-base">{p.height} cm</span>
                            </div>
                            <div className="h-2.5 w-full bg-gray-800 rounded-full overflow-hidden">
                                <div className="h-full bg-blue-500 rounded-full" style={{width: `${(p.height/p.max_height)*100}%`}}></div>
                            </div>
                        </div>
                    ))}
                </div>
            </div>
        );
    }

    function Modal({ cam, onClose }) {
        if (!cam) return null;
        return (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm" onClick={onClose}>
                <div className="bg-[#13141F] w-full max-w-3xl rounded-3xl border border-gray-700 p-10 shadow-2xl transform scale-100 transition-transform" onClick={e => e.stopPropagation()}>
                    <div className="flex justify-between items-start mb-8">
                        <div className="flex items-center gap-5">
                            <div className="w-20 h-20 rounded-full bg-blue-900/30 flex items-center justify-center text-blue-400">
                                <Icon name="video-camera" weight="fill" size={40} />
                            </div>
                            <div>
                                <h2 className="text-4xl font-bold text-white">Camera {String(cam.id).padStart(2, '0')}</h2>
                                <div className="flex items-center gap-3 mt-2">
                                    <div className="w-3 h-3 rounded-full bg-green-500 shadow-[0_0_8px_rgba(34,197,94,0.6)] animate-pulse"></div>
                                    <span className="text-base text-green-500 font-bold tracking-wide">LIVE FEED ACTIVE</span>
                                </div>
                            </div>
                        </div>
                        <button onClick={onClose} className="p-3 hover:bg-gray-800 rounded-full text-gray-400 hover:text-white"><Icon name="x" size={32} /></button>
                    </div>
                    
                    <div className="mb-10">
                        <div className="flex items-center gap-4 mb-6">
                             <span className="text-gray-400 text-lg">Species:</span>
                             <span className="font-bold text-white text-2xl">Lettuce</span>
                        </div>
                    </div>

                    <div className="space-y-8">
                        {cam.plants.map(p => (
                            <div key={p.id}>
                                <div className="flex justify-between text-base mb-3">
                                    <span className="text-gray-400 font-medium text-lg">{p.id}</span>
                                    <span className="text-white font-bold text-xl">{p.height} cm</span>
                                </div>
                                <div className="h-4 w-full bg-gray-800 rounded-full overflow-hidden">
                                    <div className="h-full bg-blue-500 rounded-full transition-all duration-500" style={{width: `${(p.height/p.max_height)*100}%`}}></div>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            </div>
        );
    }

    function App() {
        const [cameras, setCameras] = useState([]);
        const [envData, setEnvData] = useState({ temp: 0, humidity: 0 });
        const [selectedCam, setSelectedCam] = useState(null);
        const [chatOpen, setChatOpen] = useState(false);
        const [messages, setMessages] = useState([{ sender: 'bot', text: 'EcoSense OS v2.4 initialized. All sensors online.' }]);
        const [input, setInput] = useState('');
        const [loadingStage, setLoadingStage] = useState(0); 
        const [statusText, setStatusText] = useState("");
        const messagesEndRef = useRef(null);

        useEffect(() => {
            fetchData();
            const interval = setInterval(fetchData, 3000);
            return () => clearInterval(interval);
        }, []);

        useEffect(() => {
            if (chatOpen) messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
        }, [messages, chatOpen]);

        const fetchData = async () => {
            try {
                const res = await fetch('/api/data');
                const data = await res.json();
                
                // Handle new data structure
                if (data.cameras) {
                    setCameras(data.cameras);
                    setEnvData(data.environment);
                } else {
                    // Fallback for old structure just in case
                    setCameras(data);
                }
            } catch (err) { console.error(err); }
        };

        const handleRunMonitor = async () => {
            if (loadingStage > 0) return;
            
            setLoadingStage(1); // Start loading UI
            setStatusText("Initializing...");
            
            try {
                // Trigger backend
                await fetch('/api/run_monitor', { method: 'POST' });
                
                // Start polling
                const pollInterval = setInterval(async () => {
                    try {
                        const res = await fetch('/api/monitor_status');
                        const data = await res.json();
                        const status = data.status;
                        
                        setStatusText(status);
                        
                        if (status === "All done") {
                            clearInterval(pollInterval);
                            setLoadingStage(0);
                            fetchData(); // Refresh data
                        } else if (status.startsWith("Error")) {
                            clearInterval(pollInterval);
                            // Keep error visible for a moment or handle it
                            setTimeout(() => setLoadingStage(0), 3000);
                        } else {
                            // Map status to stage for progress bar width
                            // Simple mapping based on known states
                            if (status.includes("Fetching")) setLoadingStage(1);
                            else if (status.includes("Uploading")) setLoadingStage(2);
                            else if (status.includes("Calculating")) setLoadingStage(3);
                            else if (status.includes("Storing")) setLoadingStage(4);
                        }
                    } catch (e) {
                        console.error("Polling error", e);
                    }
                }, 1000);
            } catch (e) {
                console.error("Failed to start monitor", e);
                setLoadingStage(0);
            }
        };

        const sendMessage = async (e) => {
            e.preventDefault();
            if (!input.trim()) return;
            const userMsg = { sender: 'user', text: input };
            setMessages(prev => [...prev, userMsg]);
            setInput('');
            try {
                const res = await fetch('/api/chat', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({ message: userMsg.text })
                });
                const data = await res.json();
                setMessages(prev => [...prev, { sender: 'bot', text: data.response }]);
            } catch (err) {
                setMessages(prev => [...prev, { sender: 'bot', text: "Error connecting to AI." }]);
            }
        };

        // Calculate aggregates for top cards
        const avgHeight = cameras.length ? (cameras.reduce((acc, c) => acc + (c.plants.reduce((a,b)=>a+b.height,0)/c.plants.length), 0) / cameras.length).toFixed(1) : 0;
        
        return (
            <div className="flex h-screen overflow-hidden">
                {/* Sidebar */}
                <aside className="w-64 bg-[#11121F] flex flex-col border-r border-gray-800">
                    <div className="h-20 flex items-center px-6">
                        <div className="w-8 h-8 rounded bg-gradient-to-br from-cyan-400 to-blue-600 flex items-center justify-center mr-3">
                            <Icon name="plant" weight="fill" className="text-white" />
                        </div>
                        <span className="text-xl font-bold text-white tracking-wide">ECO<span className="text-blue-500">SENSE</span></span>
                    </div>
                    <nav className="flex-1 px-4 py-6 space-y-2">
                        {['Dashboard', 'Analytics', 'Cameras', 'Settings'].map(item => (
                            <div key={item} className={`flex items-center px-4 py-3 rounded-xl cursor-pointer transition-all ${item === 'Dashboard' ? 'bg-blue-600/10 text-blue-500 border border-blue-500/20' : 'text-gray-400 hover:bg-white/5 hover:text-white'}`}>
                                <Icon name={item === 'Dashboard' ? 'squares-four' : item === 'Analytics' ? 'chart-line-up' : item === 'Cameras' ? 'video-camera' : 'gear'} size={22} />
                                <span className="ml-3 font-medium">{item}</span>
                                {item === 'Dashboard' && <div className="ml-auto w-1.5 h-1.5 rounded-full bg-blue-500"></div>}
                            </div>
                        ))}
                    </nav>
                    <div className="p-4 border-t border-gray-800">
                        <div className="flex items-center gap-3 p-2 rounded-xl bg-[#1A1C2A]">
                            <div className="w-10 h-10 rounded-full bg-gradient-to-r from-pink-500 to-purple-500"></div>
                            <div>
                                <p className="text-sm font-bold text-white">Admin User</p>
                                <p className="text-xs text-gray-500">Facility Manager</p>
                            </div>
                        </div>
                    </div>
                </aside>

                {/* Main Content */}
                <main className="flex-1 flex flex-col relative bg-[#0B0C15]">
                    {/* Header */}
                    <header className="h-20 flex items-center justify-between px-8 border-b border-gray-800">
                        <div>
                            <h1 className="text-2xl font-bold text-white">Dashboard Overview</h1>
                            <p className="text-sm text-gray-500">Live monitoring active • System stable</p>
                        </div>
                        <div className="flex items-center gap-4">
                            <div className="relative">
                                <Icon name="magnifying-glass" className="absolute left-3 top-3 text-gray-500" />
                                <input type="text" placeholder="Search sensors..." className="bg-[#151621] border border-gray-700 rounded-full pl-10 pr-4 py-2 text-sm w-64 focus:outline-none focus:border-blue-500 text-white" />
                            </div>
                            <button className="p-2.5 rounded-full hover:bg-white/5 relative">
                                <Icon name="bell" size={24} className="text-gray-400" />
                                <span className="absolute top-2 right-2 w-2 h-2 bg-red-500 rounded-full"></span>
                            </button>
                            
                            {/* Run Monitor Play Button */}
                            <button 
                                onClick={handleRunMonitor} 
                                disabled={loadingStage > 0}
                                className={`p-2.5 rounded-full transition-all border border-gray-700 ${loadingStage > 0 ? 'bg-gray-800 opacity-50 cursor-not-allowed' : 'hover:bg-green-500/20 hover:text-green-400 hover:border-green-500/50'}`}
                            >
                                <Icon name={loadingStage > 0 ? "spinner" : "play"} weight="fill" className={`text-xl ${loadingStage > 0 ? 'animate-spin text-blue-400' : 'text-gray-300'}`} />
                            </button>
                        </div>
                    </header>

                    {/* Progress Bar Overlay */}
                    {loadingStage > 0 && (
                        <div className="absolute top-20 left-0 w-full z-10 bg-[#1A1C2A] border-b border-blue-500/30 px-8 py-3 shadow-lg flex items-center justify-between animate-slide-down">
                            <div className="flex items-center gap-3">
                                <Icon name="cpu" className="text-blue-400 animate-pulse" />
                                <span className="text-sm font-mono text-blue-200">{statusText}</span>
                            </div>
                            <div className="w-64 h-2 bg-gray-700 rounded-full overflow-hidden">
                                <div 
                                    className="h-full bg-gradient-to-r from-cyan-400 to-blue-600 transition-all duration-500 ease-out" 
                                    style={{width: `${(loadingStage / 4) * 100}%`}}
                                ></div>
                            </div>
                        </div>
                    )}

                    <div className="flex-1 overflow-y-auto p-8">
                        {/* Summary Cards */}
                        <div className="grid grid-cols-4 gap-6 mb-8">
                            <MetricCard title="AVG GROWTH" value={`+${avgHeight}cm`} icon="trend-up" subIcon="arrow-up-right" subColor="bg-[#102A20] text-green-500 border border-green-500/20" />
                            <MetricCard title="ACTIVE CAMERAS" value={`${cameras.length}/3`} icon="video-camera" subColor="bg-[#102030] text-blue-500 border border-blue-500/20" />
                            {/* Replaced Cards */}
                            <MetricCard title="TEMPERATURE" value={`${envData.temp}°C`} icon="thermometer" subColor="bg-[#2A1510] text-orange-500 border border-orange-500/20" />
                            <MetricCard title="HUMIDITY" value={`${envData.humidity}%`} icon="drop" subColor="bg-[#102030] text-indigo-500 border border-indigo-500/20" />
                        </div>

                        {/* Camera Grid */}
                        <div className="grid grid-cols-2 gap-6">
                            {cameras.map(cam => (
                                <CameraCard key={cam.id} cam={cam} onClick={setSelectedCam} />
                            ))}
                        </div>
                    </div>

                    {/* Chat Button */}
                    <button onClick={() => setChatOpen(!chatOpen)} className="fixed bottom-10 right-10 w-20 h-20 bg-gradient-to-tr from-cyan-500 to-blue-600 rounded-full shadow-lg hover:shadow-cyan-500/20 transition-all flex items-center justify-center z-40">
                        <Icon name="chat-centered-text" weight="fill" className="text-white text-4xl" />
                    </button>

                    {/* Chat Window */}
                    {chatOpen && (
                        <div className="fixed bottom-32 right-10 w-[500px] bg-[#13141F] rounded-3xl border border-gray-700 shadow-2xl flex flex-col overflow-hidden z-40" style={{height: '700px'}}>
                            <div className="p-6 bg-[#1A1C2A] border-b border-gray-700 flex justify-between items-center">
                                <h3 className="font-bold text-white text-xl">AI Assistant</h3>
                                <button onClick={() => setChatOpen(false)}><Icon name="x" size={24} className="text-gray-400 hover:text-white" /></button>
                            </div>
                            <div className="flex-1 p-6 overflow-y-auto space-y-4 bg-[#0B0C15]">
                                {messages.map((m, i) => (
                                    <div key={i} className={`flex ${m.sender === 'user' ? 'justify-end' : 'justify-start'}`}>
                                        <div className={`max-w-[85%] p-4 rounded-2xl text-base ${m.sender === 'user' ? 'bg-blue-600 text-white' : 'bg-[#1F2937] text-gray-200'}`}>
                                            {m.text}
                                        </div>
                                    </div>
                                ))}
                                <div ref={messagesEndRef}></div>
                            </div>
                            <form onSubmit={sendMessage} className="p-4 bg-[#1A1C2A] border-t border-gray-700 flex gap-3">
                                <input type="text" value={input} onChange={e => setInput(e.target.value)} placeholder="Type a command..." className="flex-1 bg-[#0B0C15] border border-gray-700 rounded-xl px-4 py-3 text-base text-white focus:outline-none focus:border-blue-500" />
                                <button type="submit" className="p-3 bg-blue-600 rounded-xl text-white hover:bg-blue-500"><Icon name="paper-plane-right" weight="fill" size={24} /></button>
                            </form>
                        </div>
                    )}
                    
                    {/* Modal */}
                    <Modal cam={selectedCam} onClose={() => setSelectedCam(null)} />
                </main>
            </div>
        );
    }

    const root = ReactDOM.createRoot(document.getElementById('root'));
    root.render(<App />);
    </script>
</body>
</html>"""

if __name__ == '__main__':
    app.run(debug=True)
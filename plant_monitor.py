import os
import io
import csv
import json
import time
import datetime
import requests
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload, MediaIoBaseDownload
from google.oauth2 import service_account
from roboflow import Roboflow

# --- Configuration ---
# --- Configuration ---
# Camera 1 (Main)
CAM1_FOLDER_ID = "1oPEgEYYEwrZMJ-bnT_VoeVLFvhl6ORfk"
# Camera 2
CAM2_FOLDER_ID = "1cQNixZVERAdz4dw7pMyZjvHJDSbCJ58x"
# Camera 3
CAM3_FOLDER_ID = "19LOTA0OdwBSQxYSM7JujcDmc-GcVrdMS"

CAMERAS = [
    {"id": 1, "folder_id": CAM1_FOLDER_ID},
    {"id": 2, "folder_id": CAM2_FOLDER_ID},
    {"id": 3, "folder_id": CAM3_FOLDER_ID}
]

GOOGLE_SERVICE_ACCOUNT_JSON = "service_account.json"
ROBOFLOW_API_KEY = os.environ.get("ROBOFLOW_API_KEY", "t9mYA5csCB0jyLka4CXz")
ROBOFLOW_WORKSPACE = "manans-workspace"
ROBOFLOW_PROJECT = "multi_plant_detection-bgdiy"
ROBOFLOW_VERSION = 2
REFERENCE_OBJECT_HEIGHT_INCHES = 3.346 # 8.5 cm is approx 3.346 inches
RESULTS_LOG_FILENAME = "plant_heights.csv"
RESULTS_DRIVE_FOLDER_ID = CAM1_FOLDER_ID # Keep logs in main folder or separate? User didn't specify. Using main for consistency.
api_port = os.environ.get("API_PORT", "5000")
PLANT_ENTRY_ENDPOINT = f"http://localhost:{api_port}/api/plant-entry"

# Global status tracker for UI
CURRENT_STATUS = "Idle"
STATUS_FILE = "monitor_status.json"

def set_status(status):
    global CURRENT_STATUS
    CURRENT_STATUS = status
    print(f"[Status] {status}")
    try:
        with open(STATUS_FILE, 'w') as f:
            json.dump({"status": status, "timestamp": time.time()}, f)
    except Exception as e:
        print(f"Error writing status file: {e}")

from google.oauth2.credentials import Credentials

def get_drive_service():
    creds = None
    
    # Priority 1: Environment Variable (JSON content)
    json_creds = os.environ.get("GOOGLE_CREDENTIALS_JSON")
    if json_creds:
        try:
            info = json.loads(json_creds)
            creds = service_account.Credentials.from_service_account_info(
                info, scopes=['https://www.googleapis.com/auth/drive']
            )
        except json.JSONDecodeError as e:
            print(f"Error parsing GOOGLE_CREDENTIALS_JSON: {e}")

    # Priority 2: Local token.json
    if not creds and os.path.exists('token.json'):
        try:
            creds = Credentials.from_authorized_user_file('token.json', ['https://www.googleapis.com/auth/drive'])
        except Exception:
             pass 

    # Priority 3: Local service_account.json
    if not creds or not creds.valid:
        if os.path.exists(GOOGLE_SERVICE_ACCOUNT_JSON):
             with open(GOOGLE_SERVICE_ACCOUNT_JSON) as f:
                 data = json.load(f)
             if 'type' in data and data['type'] == 'service_account':
                 creds = service_account.Credentials.from_service_account_file(
                    GOOGLE_SERVICE_ACCOUNT_JSON, scopes=['https://www.googleapis.com/auth/drive']
                 )
    
    if not creds or not creds.valid:
        raise Exception("No valid credentials found. Set GOOGLE_CREDENTIALS_JSON env var or provide key files.")

    return build('drive', 'v3', credentials=creds)

def fetch_latest_image_from_drive(folder_id: str) -> str:
    """
    Returns local file path of latest downloaded image from Drive folder.
    """
    set_status(f"Fetching from drive ({folder_id[:5]}...)")
    service = get_drive_service()
    
    # List JPG/PNG files in the folder
    query = f"'{folder_id}' in parents and (mimeType='image/jpeg' or mimeType='image/png') and trashed=false"
    results = service.files().list(
        q=query, orderBy='createdTime desc', pageSize=1, fields="files(id, name, mimeType)"
    ).execute()
    files = results.get('files', [])

    if not files:
        raise FileNotFoundError(f"No images found in Drive folder {folder_id}.")

    latest_file = files[0]
    file_id = latest_file['id']
    file_name = latest_file['name']
    
    request = service.files().get_media(fileId=file_id)
    fh = io.BytesIO()
    downloader = MediaIoBaseDownload(fh, request)
    done = False
    while done is False:
        status, done = downloader.next_chunk()

    local_path = os.path.join("/tmp" if os.name != 'nt' else os.environ.get("TEMP", "."), f"latest_plant_image_{folder_id}.jpg")
    with open(local_path, "wb") as f:
        f.write(fh.getvalue())
    
    return local_path

def infer_plant_height(image_path: str) -> dict:
    """
    Runs Roboflow inference on the image, returns dict of plant heights in inches.
    Keys are 'Plant 1', 'Plant 2', etc. based on left-to-right order.
    """
    set_status("Calculating height")
    rf = Roboflow(api_key=ROBOFLOW_API_KEY)
    project = rf.workspace(ROBOFLOW_WORKSPACE).project(ROBOFLOW_PROJECT)
    model = project.version(ROBOFLOW_VERSION).model
    
    # Remove overlap argument as it caused an error
    predictions = model.predict(image_path, confidence=40).json()
    
    # Parse predictions based on user-specified classes
    ref_objs = [p for p in predictions['predictions'] if p['class'] == 'Reference']
    plant_a_objs = [p for p in predictions['predictions'] if p['class'] == 'plant A']
    plant_b_objs = [p for p in predictions['predictions'] if p['class'] == 'plant B']
    
    if not ref_objs:
        # Fallback to 'ref_obj' if 'Reference' not found, just in case
        ref_objs = [p for p in predictions['predictions'] if p['class'] == 'ref_obj']
        if not ref_objs:
            raise ValueError("Reference object ('Reference') not found in image.")
            
    # Use the most confident ref_obj
    ref_obj = max(ref_objs, key=lambda x: x['confidence'])
    
    # Calculate conversion factor
    ref_pixel_height = ref_obj['height']
    if ref_pixel_height == 0:
         raise ValueError("Reference object has 0 height.")
    conversion_factor = REFERENCE_OBJECT_HEIGHT_INCHES / ref_pixel_height
    
    results = {}
    
    # Process Plant A -> Plant 1 (P-1-1)
    if plant_a_objs:
        plant_a = max(plant_a_objs, key=lambda x: x['confidence'])
        height_inches_a = plant_a['height'] * conversion_factor
        results["Plant 1"] = height_inches_a
    else:
        print("Warning: 'plant A' not found.")

    # Process Plant B -> Plant 2 (P-1-2)
    if plant_b_objs:
        plant_b = max(plant_b_objs, key=lambda x: x['confidence'])
        height_inches_b = plant_b['height'] * conversion_factor
        results["Plant 2"] = height_inches_b
    else:
        print("Warning: 'plant B' not found.")
        
    return results

def update_website_with_height(camera_id: int, plant_name: str, timestamp: str, height_inches: float) -> None:
    """
    Sends the result to the existing website backend API.
    """
    set_status(f"Uploading Cam {camera_id} data") 
    payload = {
        "camera_id": camera_id,
        "name": plant_name,
        "timestamp": timestamp,
        "height_inches": height_inches
    }
    try:
        response = requests.post(PLANT_ENTRY_ENDPOINT, json=payload)
        response.raise_for_status()
    except Exception as e:
        print(f"Failed to update website for Cam {camera_id} {plant_name}: {e}")

def log_and_sync_result(camera_id: int, plant_name: str, timestamp: str, height_inches: float) -> None:
    """
    Appends a log entry locally and syncs the log file to Google Drive.
    """
    # Parse timestamp for date/time
    dt = datetime.datetime.fromisoformat(timestamp)
    date_str = dt.strftime("%Y-%m-%d")
    time_str = dt.strftime("%H:%M:%S")
    
    # Append to local CSV
    file_exists = os.path.isfile(RESULTS_LOG_FILENAME)
    with open(RESULTS_LOG_FILENAME, 'a', newline='') as csvfile:
        writer = csv.writer(csvfile)
        if not file_exists:
            writer.writerow(['camera_id', 'plant_name', 'date', 'time', 'height_inches'])
        writer.writerow([camera_id, plant_name, date_str, time_str, round(height_inches, 2)])
        
    # Sync to Drive
    service = get_drive_service()
    
    # Check if file exists in Drive
    query = f"'{RESULTS_DRIVE_FOLDER_ID}' in parents and name = '{RESULTS_LOG_FILENAME}' and trashed=false"
    results = service.files().list(q=query, spaces='drive', fields='files(id)').execute()
    files = results.get('files', [])
    
    media = MediaIoBaseUpload(io.BytesIO(open(RESULTS_LOG_FILENAME, 'rb').read()), mimetype='text/csv', resumable=True)
    
    if files:
        # Update existing
        file_id = files[0]['id']
        service.files().update(fileId=file_id, media_body=media).execute()
    else:
        # Create new
        file_metadata = {
            'name': RESULTS_LOG_FILENAME,
            'parents': [RESULTS_DRIVE_FOLDER_ID]
        }
        service.files().create(body=file_metadata, media_body=media, fields='id').execute()

def process_latest_plant_image(dummy_arg: str = "") -> None:
    """
    Iterates through all configured cameras, fetches latest image, runs inference,
    updates website, and logs results.
    """
    try:
        for cam in CAMERAS:
            cam_id = cam['id']
            folder_id = cam['folder_id']
            print(f"Processing Camera {cam_id}...")
            
            try:
                if not folder_id:
                     print(f"Skipping Camera {cam_id}: No folder ID configured.")
                     continue
                     
                image_path = fetch_latest_image_from_drive(folder_id)
                
                heights = infer_plant_height(image_path)
                
                timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
                
                for p_name, height in heights.items():
                    # Update website
                    update_website_with_height(cam_id, p_name, timestamp, height)
                    
                    # Log and sync
                    log_and_sync_result(cam_id, p_name, timestamp, height)
                    
            except FileNotFoundError as e:
                print(f"Error Camera {cam_id}: {e}")
                # Continue to next camera
            except Exception as e:
                print(f"Error Camera {cam_id}: {e}")
                # Continue
                
        set_status("All done")
            
    except Exception as e:
        print(f"Critical Error: {e}")
        set_status(f"Error: {str(e)}")
        # Don't re-raise, allow partial success
        
if __name__ == "__main__":
    process_latest_plant_image()

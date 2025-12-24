import requests
import sys

print("Testing requests import...")
try:
    import requests
    print("Requests imported successfully.")
except ImportError:
    print("Error: requests module not found.")
    sys.exit(1)

url = 'https://docs.google.com/spreadsheets/d/1Tb5_AMiqZQUDHSDy50Mg5MW5tRj1Utx7NDI_YU3RYeA/export?format=csv'
print(f"Testing connectivity to {url}...")

try:
    response = requests.get(url, timeout=5)
    print(f"Status Code: {response.status_code}")
    if response.status_code == 200:
        print("Content preview:")
        print(response.text[:200])
    else:
        print("Failed to fetch data.")
except Exception as e:
    print(f"Connection failed: {e}")

import requests
response = requests.get('http://127.0.0.1:5000/api/chart-data')
print(f"API返回数据: {response.json()}")
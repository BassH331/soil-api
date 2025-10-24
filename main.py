import requests
from flask import Flask, request, jsonify
from datetime import datetime, timezone
import os
import time
import logging

# Initialize Flask app
app = Flask(__name__)

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# API key and base URL for AgroMonitoring
API_KEY = os.getenv("AGRO_API_KEY")  # Must be set in Render environment variables
if not API_KEY:
    logger.error("AGRO_API_KEY environment variable is not set")
    raise ValueError("AGRO_API_KEY environment variable is required")
BASE_URL = "https://api.agromonitoring.com/agro/1.0/weather"

# Default coordinates for University of Mpumalanga (Mbombela campus)
DEFAULT_LAT = -25.43542
DEFAULT_LON = 30.98083
LOCATION_NAME = "University of Mpumalanga, Mbombela, South Africa"

# Simple in-memory cache for stable feed (expires every 300 seconds / 5 minutes)
_cache = {"data": None, "timestamp": 0}
CACHE_TTL = 300  # 5 minutes

def fetch_weather_data(lat, lon, api_key):
    """Fetch weather data from AgroMonitoring API."""
    try:
        # Validate latitude and longitude
        lat = float(lat)
        lon = float(lon)
        if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
            logger.warning(f"Invalid coordinates: lat={lat}, lon={lon}")
            return None, {"error": "Invalid latitude or longitude"}, 400

        # Construct the API URL with parameters
        url = f"{BASE_URL}?lat={lat}&lon={lon}&appid={api_key}"
        logger.info(f"Fetching weather data from {url}")
        
        # Make the API request
        response = requests.get(url)
        response.raise_for_status()
        
        return response.json(), None, 200
    
    except requests.exceptions.HTTPError as http_err:
        logger.error(f"HTTP error occurred: {http_err}")
        return None, {"error": f"HTTP error occurred: {http_err}"}, 500
    except requests.exceptions.RequestException as req_err:
        logger.error(f"Error fetching data: {req_err}")
        return None, {"error": f"Error fetching data: {req_err}"}, 500
    except ValueError as json_err:
        logger.error(f"Error parsing JSON response: {json_err}")
        return None, {"error": f"Error parsing JSON response: {json_err}"}, 500
    except (TypeError, ValueError):
        logger.warning(f"Invalid latitude or longitude format: lat={lat}, lon={lon}")
        return None, {"error": "Invalid latitude or longitude format"}, 400

def format_weather_data(data, lat, lon):
    """Format weather data into a structured response."""
    if not data:
        logger.error("No data provided to format")
        return None
    
    try:
        # Extract relevant fields
        timestamp = data.get('dt')
        date_time = datetime.fromtimestamp(timestamp, timezone.utc).strftime('%Y-%m-%d %H:%M:%S') if timestamp else "N/A"
        
        weather = data.get('weather', [{}])[0]
        main = data.get('main', {})
        wind = data.get('wind', {})
        clouds = data.get('clouds', {})
        
        # Convert Kelvin to Celsius where applicable
        def k_to_c(kelvin):
            return round(kelvin - 273.15, 2) if isinstance(kelvin, (int, float)) else 'N/A'
        
        # Structure the response
        formatted_data = {
            "location": {
                "name": LOCATION_NAME,
                "latitude": lat,
                "longitude": lon
            },
            "datetime_utc": date_time,
            "weather": {
                "main": weather.get('main', 'N/A'),
                "description": weather.get('description', 'N/A'),
                "icon": weather.get('icon', 'N/A')
            },
            "main": {
                "temperature_k": main.get('temp', 'N/A'),
                "temperature_c": k_to_c(main.get('temp')),
                "feels_like_k": main.get('feels_like', 'N/A'),
                "feels_like_c": k_to_c(main.get('feels_like')),
                "temp_min_k": main.get('temp_min', 'N/A'),
                "temp_min_c": k_to_c(main.get('temp_min')),
                "temp_max_k": main.get('temp_max', 'N/A'),
                "temp_max_c": k_to_c(main.get('temp_max')),
                "pressure_hpa": main.get('pressure', 'N/A'),
                "humidity_percent": main.get('humidity', 'N/A')
            },
            "wind": {
                "speed_ms": wind.get('speed', 'N/A'),
                "direction_degrees": wind.get('deg', 'N/A'),
                "gust_ms": wind.get('gust', 'N/A')
            },
            "clouds": {
                "cloudiness_percent": clouds.get('all', 'N/A')
            },
            "precipitation": {
                "rain_3h_mm": data.get('rain', {}).get('3h', 'N/A'),
                "snow_3h_mm": data.get('snow', {}).get('3h', 'N/A')
            }
        }
        logger.info("Successfully formatted weather data")
        return formatted_data
    
    except KeyError as e:
        logger.error(f"Error processing data: Missing key {e}")
        return None, {"error": f"Error processing data: Missing key {e}"}, 500

def get_cached_or_fresh_data(lat, lon):
    """Get data from cache or fetch fresh if expired."""
    current_time = time.time()
    if _cache["data"] and (current_time - _cache["timestamp"]) < CACHE_TTL:
        logger.info("Returning cached weather data")
        return _cache["data"], None, 200
    
    data, error, status_code = fetch_weather_data(lat, lon, API_KEY)
    if error:
        return None, error, status_code
    
    formatted_data = format_weather_data(data, lat, lon)
    if not formatted_data:
        return None, {"error": "Failed to format weather data"}, 500
    
    # Update cache
    _cache["data"] = formatted_data
    _cache["timestamp"] = current_time
    logger.info("Updated cache with fresh weather data")
    
    return formatted_data, None, 200

# Root endpoint for API information
@app.route('/', methods=['GET'])
def index():
    """API root endpoint with usage information."""
    logger.info("Accessing root endpoint")
    return jsonify({
        "message": "Welcome to the University of Mpumalanga Weather API",
        "location": LOCATION_NAME,
        "coordinates": {"lat": DEFAULT_LAT, "lon": DEFAULT_LON},
        "endpoints": {
            "/current": {
                "method": "GET",
                "description": "Fetch latest weather for University of Mpumalanga (cached for stability)",
                "example": "/current"
            },
            "/weather": {
                "method": "GET",
                "description": "Fetch weather for custom coordinates",
                "parameters": {
                    "lat": "Latitude (-90 to 90)",
                    "lon": "Longitude (-180 to 180)"
                },
                "example": f"/weather?lat={DEFAULT_LAT}&lon={DEFAULT_LON}"
            }
        }
    }), 200

# Endpoint for current weather at University of Mpumalanga
@app.route('/current', methods=['GET'])
def get_current_weather():
    """Fetch latest weather data for University of Mpumalanga."""
    logger.info("Fetching current weather for University of Mpumalanga")
    formatted_data, error, status_code = get_cached_or_fresh_data(DEFAULT_LAT, DEFAULT_LON)
    if error:
        return jsonify(error), status_code
    return jsonify(formatted_data), 200

# Endpoint to get weather data by latitude and longitude
@app.route('/weather', methods=['GET'])
def get_weather():
    """Fetch weather data for given latitude and longitude."""
    lat = request.args.get('lat', DEFAULT_LAT)
    lon = request.args.get('lon', DEFAULT_LON)
    logger.info(f"Fetching weather for lat={lat}, lon={lon}")
    
    formatted_data, error, status_code = get_cached_or_fresh_data(lat, lon)
    if error:
        return jsonify(error), status_code
    
    return jsonify(formatted_data), 200

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(host='0.0.0.0', port=port)

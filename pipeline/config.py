"""Static configuration: cities, pollutants, API and health thresholds."""

API_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
USER_AGENT = "dhaka-air-quality-pipeline/1.0 (+https://github.com/kazirezwan/dhaka-air-quality-pipeline)"
TIMEZONE = "Asia/Dhaka"
MAX_PAST_DAYS = 92  # Open-Meteo air-quality API limit

# The eight divisional headquarters of Bangladesh
CITIES = {
    "Dhaka": (23.8103, 90.4125),
    "Chattogram": (22.3569, 91.7832),
    "Khulna": (22.8456, 89.5403),
    "Rajshahi": (24.3745, 88.6042),
    "Sylhet": (24.8949, 91.8687),
    "Barishal": (22.7010, 90.3535),
    "Rangpur": (25.7439, 89.2752),
    "Mymensingh": (24.7471, 90.4203),
}

POLLUTANTS = ["pm2_5", "pm10", "nitrogen_dioxide", "sulphur_dioxide", "ozone", "carbon_monoxide", "us_aqi"]
EXPECTED_UNITS = {
    "pm2_5": "μg/m³", "pm10": "μg/m³", "nitrogen_dioxide": "μg/m³", "sulphur_dioxide": "μg/m³",
    "ozone": "μg/m³", "carbon_monoxide": "μg/m³", "us_aqi": "USAQI",
}
# plausibility bounds used by the data contract (values outside are rejected, not clipped)
BOUNDS = {"pm2_5": (0, 2000), "pm10": (0, 5000), "nitrogen_dioxide": (0, 2000), "sulphur_dioxide": (0, 2000),
          "ozone": (0, 2000), "carbon_monoxide": (0, 100000), "us_aqi": (0, 1000)}

# WHO 2021 air quality guidelines, 24-hour means (μg/m³)
WHO_24H = {"pm2_5": 15.0, "pm10": 45.0}

# US EPA AQI categories
AQI_CATEGORIES = [(50, "Good"), (100, "Moderate"), (150, "Unhealthy for sensitive groups"),
                  (200, "Unhealthy"), (300, "Very unhealthy"), (10_000, "Hazardous")]


def aqi_category(aqi: float | None) -> str | None:
    if aqi is None:
        return None
    for upper, name in AQI_CATEGORIES:
        if aqi <= upper:
            return name
    return "Hazardous"

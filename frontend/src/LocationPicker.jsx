import { useEffect, useState } from "react";
import {
  MapContainer,
  TileLayer,
  Marker,
  useMapEvents,
  useMap,
} from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const locationIcon = new L.Icon({
  iconUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon.png",
  iconRetinaUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon-2x.png",
  shadowUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png",
  iconSize: [25, 41],
  iconAnchor: [12, 41],
});

function MapClickHandler({ setPosition }) {
  useMapEvents({
    click(event) {
      setPosition([event.latlng.lat, event.latlng.lng]);
    },
  });

  return null;
}

function MapRecenter({ position }) {
  const map = useMap();

  useEffect(() => {
    map.setView(position, map.getZoom());
  }, [position, map]);

  return null;
}

export default function LocationPicker({ onConfirm, onClose }) {
  const geolocationAvailable =
    typeof navigator !== "undefined" && Boolean(navigator.geolocation);

  const [position, setPosition] = useState([12.9716, 77.5946]);
  const [loading, setLoading] = useState(geolocationAvailable);
  const [address, setAddress] = useState(
    geolocationAvailable
      ? "Finding your location..."
      : "GPS is not available. Move the map pin to the issue location."
  );
  const [addressLoading, setAddressLoading] = useState(false);

  useEffect(() => {
    // GPS-unavailable state is initialized above, avoiding a synchronous
    // state update inside this effect. Manual map selection remains available.
    if (!geolocationAvailable) return undefined;

    navigator.geolocation.getCurrentPosition(
      (result) => {
        setPosition([result.coords.latitude, result.coords.longitude]);
        setLoading(false);
      },
      () => {
        setAddress(
          "GPS permission unavailable. Move the map pin to the issue location."
        );
        setLoading(false);
      },
      {
        enableHighAccuracy: true,
        timeout: 15000,
        maximumAge: 0,
      }
    );

    return undefined;
  }, [geolocationAvailable]);

  useEffect(() => {
    let active = true;

    async function getAddress() {
      setAddressLoading(true);

      try {
        const response = await fetch(
          `https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${position[0]}&lon=${position[1]}`
        );

        if (!response.ok) {
          throw new Error("Address lookup failed");
        }

        const data = await response.json();

        if (active) {
          setAddress(data.display_name || "Selected map location");
        }
      } catch {
        if (active) {
          setAddress("Selected map location");
        }
      } finally {
        if (active) {
          setAddressLoading(false);
        }
      }
    }

    getAddress();

    return () => {
      active = false;
    };
  }, [position]);

  return (
    <div
      className="location-picker-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Choose issue location"
    >
      <div className="location-picker-modal">
        <header className="location-picker-header">
          <h2>Choose Issue Location</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close location selection"
          >
            ✕
          </button>
        </header>

        <p className="location-picker-help">
          The pin marks the civic issue, not necessarily your current position.
          Tap the map or drag the pin to the exact spot.
        </p>

        {loading && (
          <p className="location-picker-status">
            Detecting GPS location. You can still move the map pin.
          </p>
        )}

        <MapContainer
          center={position}
          zoom={15}
          className="location-map"
          scrollWheelZoom
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          <MapRecenter position={position} />
          <MapClickHandler setPosition={setPosition} />

          <Marker
            position={position}
            icon={locationIcon}
            draggable
            eventHandlers={{
              dragend(event) {
                const point = event.target.getLatLng();
                setPosition([point.lat, point.lng]);
              },
            }}
          />
        </MapContainer>

        <section className="location-picker-address">
          <strong>
            {addressLoading
              ? "Updating selected address..."
              : "Selected issue location"}
          </strong>
          <p>{address}</p>
        </section>

        <footer className="location-picker-actions">
          <button
            type="button"
            className="location-cancel-button"
            onClick={onClose}
          >
            Cancel
          </button>
          <button
            type="button"
            className="location-confirm-button"
            onClick={() =>
              onConfirm({
                latitude: position[0],
                longitude: position[1],
                location: address,
              })
            }
          >
            Confirm Location
          </button>
        </footer>
      </div>
    </div>
  );
}

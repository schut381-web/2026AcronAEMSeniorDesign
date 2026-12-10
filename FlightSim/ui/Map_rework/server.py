from flask import Flask, send_file, send_from_directory, make_response
from flask_cors import CORS 
import sqlite3
import io, os, gzip
from pathlib import Path

searchpath = Path(".")

# Regex search to find map database file and static folder for maplibregl JS functionality offline

for path in searchpath.rglob("*"):
    if path.is_file() and path.name.endswith("minneapolis.mbtiles"):
        MBTILES_PATH = os.path.abspath(path)
        print(MBTILES_PATH)
    elif path.is_dir() and path.name == "static" and path.parent.name == "Map_rework":
        STATIC_PATH = os.path.abspath(path)
        print(STATIC_PATH)

## error and kill if not found

if not STATIC_PATH or not MBTILES_PATH:
    raise FileNotFoundError

# create flask app and bind STATIC_PATH to /static endpoint on server

app = Flask(__name__, static_folder=STATIC_PATH,static_url_path='/static')

CORS(app)

# Endpoint to serve the style.json file

@app.route('/style.json')
def serve_style():
    return send_from_directory('.', 'style.json')

# Endpoint to serve vector tiles (.pbf) from MBTiles

@app.route('/tiles/<int:z>/<int:x>/<int:y>.pbf')
def serve_vector_tile(z, x, y):
    
    tms_y = (1 << z) - 1 - y
    # tms_y = y
    
    conn = sqlite3.connect(MBTILES_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT tile_data FROM tiles WHERE zoom_level = ? AND tile_column = ? AND tile_row = ?",
        (z, x, tms_y)
    )
    row = cursor.fetchone()
    conn.close()

    if row:
        # unzip data to properly recover information
        
        tile_data = row[0]

        tile_data = gzip.decompress(tile_data)

        response = make_response(send_file(
            io.BytesIO(tile_data),
            mimetype='application/vnd.mapbox-vector-tile'
        ))
        response.headers['Content-Encoding'] = 'identity'
        return response
    print(f"[MISSING TILE] Zoom: {z}, X: {x}, Y: {y} (Tried TMS Y: {tms_y})")
    return "", 404


@app.route('/fonts/<path:fontstack>/<range_str>.pbf')
def serve_font(fontstack, range_str):
    # map requests fonts from static fonts endpoint, unavoidable but cross-platforms
    if app.static_folder:
        fonts_dir = os.path.join(app.static_folder, "fonts")
        font_folder = os.path.join(fonts_dir, fontstack)
    
        filename = f"{range_str}.pbf"
    else :
        raise FileNotFoundError
    return send_from_directory(font_folder, filename)
    

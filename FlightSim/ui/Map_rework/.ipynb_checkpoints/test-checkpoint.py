import leafmap.foliumap as leafmap
import webbrowser
import json

with open("style_updated.json", "r", encoding="utf-8") as file:
    data = json.load(file)

url = "minneapolis.pmtiles"
metadata = leafmap.pmtiles_metadata(url)
print(f"layer names: {metadata['layer_names']}")
print(f"bounds: {metadata['bounds']}")

leafmap.start_server(port=8000)

m = leafmap.Map(center=(40, -100), zoom=4)

m.add_pmtiles(url, show=True, zoom_to_layer=True, style=data)
m

m.save("my_map.html")

webbrowser.open("my_map.html")
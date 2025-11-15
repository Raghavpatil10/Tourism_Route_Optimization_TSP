from flask import Flask, render_template, request, jsonify
import requests

app = Flask(__name__)

# <-- PUT YOUR REAL ORS KEY HERE -->
ORS_API_KEY = "eyJvcmciOiI1YjNjZTM1OTc4NTExMTAwMDFjZjYyNDgiLCJpZCI6IjY1ODcxZWEwYjkxNjRiZWVhODJkMDExOTExNjMwMDA4IiwiaCI6Im11cm11cjY0In0="

@app.route('/')
def index():
    return render_template('index.html')

def get_distance_matrix(hotel, spots):
    """
    Returns matrix (meters) for locations: [hotel, spot1, spot2, ...]
    """
    coords = [[hotel['lng'], hotel['lat']]] + [[s['lng'], s['lat']] for s in spots]
    url = "https://api.openrouteservice.org/v2/matrix/driving-car"
    headers = {
        "Authorization": ORS_API_KEY,
        "Content-Type": "application/json"
    }
    body = {
        "locations": coords,
        "metrics": ["distance"]
    }
    r = requests.post(url, json=body, headers=headers)
    r.raise_for_status()
    return r.json()["distances"]


#TSP algorithm

def nearest_neighbor_from_hotel(matrix):
    """
    matrix is NxN (meters), index 0 = hotel, 1..n = spots
    Returns: order (list of indices in matrix, starting with 0 then visiting spots, NOT including final return),
             visit_log list, total_distance_km
    """
    n = len(matrix)
    visited = [False] * n
    order = [0]   # start at hotel index 0
    visited[0] = True
    current = 0
    total_m = 0.0
    visit_log = []

    # iterate until all spots visited (indices 1..n-1)
    while len(order) < n:
        nearest = None
        nearest_d = float("inf")
        for j in range(1, n):
            if not visited[j]:
                d = matrix[current][j]
                # ignore zero or invalid distances
                if d > 0 and d < nearest_d:
                    nearest_d = d
                    nearest = j
        if nearest is None:
            # no reachable unvisited node (shouldn't happen), break
            break
        # record leg
        visit_log.append({
            "from_index": current,            # 0 -> hotel, >0 -> original spot index
            "to_index": nearest,
            "from_label": "Hotel" if current == 0 else f"Spot {current}",
            "to_label": f"Spot {nearest}",
            "distance_km": round(nearest_d / 1000, 2)
        })
        total_m += nearest_d
        visited[nearest] = True
        order.append(nearest)
        current = nearest

    # return leg back to hotel
    back_d = matrix[current][0]
    visit_log.append({
        "from_index": current,
        "to_index": 0,
        "from_label": f"Spot {current}",
        "to_label": "Hotel",
        "distance_km": round(back_d / 1000, 2)
    })
    total_m += back_d

    total_km = round(total_m / 1000, 2)
    return order, visit_log, total_km

@app.route('/calculate', methods=['POST'])
def calculate():
    data = request.get_json()
    hotel = data.get('hotel')
    spots = data.get('spots', [])

    if not hotel or len(spots) < 1:
        return jsonify({"error": "hotel and at least one spot required"}), 400

    try:
        matrix = get_distance_matrix(hotel, spots)
    except requests.exceptions.HTTPError as e:
        # include response content if available for debugging
        try:
            print("Matrix API error:", e.response.text)
        except Exception:
            print("Matrix API error:", e)
        return jsonify({"error": "Matrix API failed (403/invalid key or permission)"}), 500
    except Exception as e:
        print("Matrix API failed:", e)
        return jsonify({"error": "Matrix API failed"}), 500

    # run nearest neighbour starting at hotel
    order_indices, visit_log, total_km = nearest_neighbor_from_hotel(matrix)
    # order_indices includes 0 (hotel) first, then spots indices (1..n)
    # we want to return the visiting order of spots only (in coordinates) and also original indices
    visiting_spot_indices = [i for i in order_indices if i != 0]  # e.g. [3,1,2]
    # map indices (1..n-1) to spots list (0-based)
    ordered_spots = [spots[i - 1] for i in visiting_spot_indices]

    # Also return best_order_indices so frontend can show original spot numbers (1..n)
    return jsonify({
        "best_order_indices": visiting_spot_indices,   # e.g. [3,1,2]
        "best_order": ordered_spots,                   # coords in visiting order
        "visit_log": visit_log,
        "total_distance": total_km
    })

if __name__ == '__main__':
    app.run(debug=True, port=5001)

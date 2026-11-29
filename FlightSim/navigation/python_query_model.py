"""Local airport route planner using A* on a coarse, snapped route grid."""
from heapq import heappop, heappush
from itertools import count
from math import ceil, cos, hypot, radians, sqrt

from navigation.planner import distance_nm, plan_route, WAYPOINT_SPACING_NM

GRID_SPACING_NM = 10.0
MAX_EXPANSIONS = 100_000


class PythonQueryModel:
    """Resolve an airport locally and build a route without contacting Ollama. runs pn slower computers as ollama
takes a lot of processing power"""
    def parse(self, text, database):
        if not text.strip():
            raise ValueError('Enter a destination first.')
        query = text.casefold()
        if any(term in query for term in ('fastest', 'quickest', 'time', 'battery', 'energy')):
            raise ValueError('Only shortest distance is supported.')

        matches = []
        for airport in database['airports']:
            labels = {airport['id'], airport['name'], *airport.get('aliases', [])}
            if any(label and label.casefold() in query for label in labels):
                matches.append(airport)
        if len(matches) != 1:
            raise ValueError('Destination unclear or unavailable. Enter one airport name or ID.')

        airports = {airport['id']: airport for airport in database['airports']}
        start, end = airports[database['origin']], matches[0]
        if start['id'] == end['id']:
            raise ValueError('Destination is the current origin. Choose another airport.')

        points = self._astar_waypoints(start, end)
        route = plan_route(database, {
            'destination_id': end['id'],
            'optimization': 'distance',
            'waypoints': points,
            'route_id': 'PYTHON_ASTAR',
        }, check_detour=False)
        print(f'[Python A* route] {len(points)} waypoints from {start["id"]} to {end["id"]}.', flush=True)
        return route

    @staticmethod
    def _astar_waypoints(start, end):
        """finds an approximate path from the origin airport to the destination and fills it with waypoints."""
        mid_lat = (start['lat'] + end['lat']) / 2
        lon_scale = max(0.01, cos(radians(mid_lat)))
        target_x = (end['lon'] - start['lon']) * 60 * lon_scale
        #  Convert the longitude difference into approximate nautical miles.
        if target_x > 10_800 * lon_scale:
            target_x -= 21_600 * lon_scale
        elif target_x < -10_800 * lon_scale:
            target_x += 21_600 * lon_scale
        target_y = (end['lat'] - start['lat']) * 60
        goal = (round(target_x / GRID_SPACING_NM), round(target_y / GRID_SPACING_NM))
        if goal == (0, 0):
            goal = (1, 0)
        """straight line distance check"""
        def heuristic(node):
            return hypot(goal[0] - node[0], goal[1] - node[1]) * GRID_SPACING_NM

        serial = count()
        frontier = [(heuristic((0, 0)), next(serial), (0, 0))]
        came_from = {}
        costs = {(0, 0): 0.0}
        closed = set()
        """case to make sure waypoints care next to each other"""
        neighbors = [(dx, dy, GRID_SPACING_NM * (sqrt(2) if dx and dy else 1.0))
                     for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
        """early check"""
        for _ in range(MAX_EXPANSIONS):
            if not frontier:
                raise ValueError('A* could not find a route on the waypoint grid.')
            _, _, current = heappop(frontier)
            if current in closed:
                continue
            if current == goal:
                break
            closed.add(current)
            for dx, dy, step_cost in neighbors:
                nxt = current[0] + dx, current[1] + dy
                candidate = costs[current] + step_cost
                if candidate < costs.get(nxt, float('inf')):
                    costs[nxt] = candidate
                    came_from[nxt] = current
                    heappush(frontier, (candidate + heuristic(nxt), next(serial), nxt))
        else:
            raise ValueError('A* route search exceeded its grid expansion limit.')
        """waypoint creation"""
        grid_path = [goal]
        while grid_path[-1] != (0, 0):
            grid_path.append(came_from[grid_path[-1]])
        grid_path.reverse()
        coordinates = [(start['lat'], start['lon'])]
        for gx, gy in grid_path[1:-1]:
            lat = start['lat'] + gy * GRID_SPACING_NM / 60
            lon = start['lon'] + gx * GRID_SPACING_NM / (60 * lon_scale)
            lon = (lon + 180) % 360 - 180
            coordinates.append((lat, lon))
        coordinates.append((end['lat'], end['lon']))

        waypoints = [{'id': start['id'], 'lat': start['lat'], 'lon': start['lon']}]
        next_id = 1
        for (lat1, lon1), (lat2, lon2) in zip(coordinates, coordinates[1:]):
            leg_nm = distance_nm({'lat': lat1, 'lon': lon1}, {'lat': lat2, 'lon': lon2})
            segments = max(1, ceil(leg_nm / (WAYPOINT_SPACING_NM * 0.8)))
            for index in range(1, segments + 1):
                fraction = index / segments
                # Linear interpolation
                # final point is set from the airport record to retain precision.
                lat = lat1 + (lat2 - lat1) * fraction
                lon_delta = (lon2 - lon1 + 180) % 360 - 180
                lon = (lon1 + lon_delta * fraction + 180) % 360 - 180
                if index == segments and (lat2, lon2) == (end['lat'], end['lon']):
                    waypoints.append({'id': end['id'], 'lat': end['lat'], 'lon': end['lon']})
                else:
                    waypoints.append({'id': f'WP-{next_id}', 'lat': lat, 'lon': lon})
                    next_id += 1
                if len(waypoints) > 2000:
                    raise ValueError('Route exceeds the 2000-waypoint limit.')
        return waypoints

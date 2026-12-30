import streamlit as st
import pandas as pd
import folium
import requests
from streamlit_folium import st_folium
from ortools.constraint_solver import pywrapcp, routing_enums_pb2


st.set_page_config(
    page_title="Tow Route Optimizer",
    layout="wide"
)


st.title("Tow Route Optimizer")


# ----------------------
# Load Excel
# ----------------------

properties = pd.read_excel("propertiestowing.xlsx")

properties["Name"] = (
    properties["Name"]
    .astype(str)
    .str.strip()
)


# ----------------------
# Starting locations
# ----------------------

st.subheader("Choose Starting Location")


yards = properties[
    properties["Name"].str.upper().isin(
        ["NORTH START", "HENDERSON START"]
    )
]


starting_locations = {}

for _, row in yards.iterrows():
    starting_locations[row["Name"]] = row


if not starting_locations:
    st.error("Starting locations not found.")
    st.stop()


start = st.selectbox(
    "Starting location:",
    list(starting_locations.keys())
)


# ----------------------
# Ending preference
# ----------------------

route_type = st.radio(
    "Where should the route end?",
    [
        "Return to starting location",
        "End at final property"
    ]
)


# ----------------------
# Select properties
# ----------------------

tow_properties = properties[
    ~properties["Name"].str.upper().isin(
        ["NORTH START", "HENDERSON START"]
    )
]


selected_properties = st.multiselect(
    "Properties needing service:",
    tow_properties["Name"].tolist()
)



# ----------------------
# OSRM matrix
# ----------------------

def get_time_matrix(locations):

    coords = ";".join(
        [
            f"{row['X']},{row['Y']}"
            for _, row in locations.iterrows()
        ]
    )

    url = (
        "https://router.project-osrm.org/table/v1/driving/"
        + coords
        + "?annotations=duration"
    )

    response = requests.get(url)

    return response.json()["durations"]



# ----------------------
# OSRM route geometry
# ----------------------

def get_route_geometry(route_locations):

    coords = ";".join(
        [
            f"{row['X']},{row['Y']}"
            for _, row in route_locations.iterrows()
        ]
    )

    url = (
        "https://router.project-osrm.org/route/v1/driving/"
        + coords
        + "?overview=full&geometries=geojson"
    )

    response = requests.get(url)

    data = response.json()

    return data["routes"][0]["geometry"]["coordinates"]



# ----------------------
# Optimize
# ----------------------

if selected_properties:


    selected_data = properties[
        properties["Name"].isin(selected_properties)
    ]


    start_row = properties[
        properties["Name"] == start
    ]


    locations = pd.concat(
        [
            start_row,
            selected_data
        ],
        ignore_index=True
    )


    if st.button("Optimize Route"):


        with st.spinner(
            "Finding fastest route..."
        ):


            durations = get_time_matrix(
                locations
            )


            manager = pywrapcp.RoutingIndexManager(
                len(durations),
                1,
                0
            )


            routing = pywrapcp.RoutingModel(
                manager
            )


            def callback(
                from_index,
                to_index
            ):

                return int(
                    durations[
                        manager.IndexToNode(from_index)
                    ][
                        manager.IndexToNode(to_index)
                    ]
                )


            callback_index = (
                routing.RegisterTransitCallback(
                    callback
                )
            )


            routing.SetArcCostEvaluatorOfAllVehicles(
                callback_index
            )


            params = (
                pywrapcp.DefaultRoutingSearchParameters()
            )


            params.first_solution_strategy = (
                routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
            )


            solution = routing.SolveWithParameters(
                params
            )


            if solution:

                ordered_indexes = []

                index = routing.Start(0)


                while not routing.IsEnd(index):

                    ordered_indexes.append(
                        manager.IndexToNode(index)
                    )

                    index = solution.Value(
                        routing.NextVar(index)
                    )


                ordered_locations = locations.iloc[
                    ordered_indexes
                ]


                if route_type == "Return to starting location":

                    ordered_locations = pd.concat(
                        [
                            ordered_locations,
                            start_row
                        ]
                    )


                st.session_state.route_locations = (
                    ordered_locations
                )


            else:

                st.error(
                    "Could not find route."
                )



# ----------------------
# Display :3
# ----------------------

if "route_locations" in st.session_state:

    route_locations = st.session_state.route_locations

    st.subheader("Optimized Route")

    for i, (_, row) in enumerate(route_locations.iterrows()):
        st.write(f"{i}. {row['Name']}")

    # Map

    st.subheader("Map")

    route_map = folium.Map(
        location=[
            route_locations.iloc[0]["Y"],
            route_locations.iloc[0]["X"]
        ],
        zoom_start=11
    )

    geometry = get_route_geometry(route_locations)

    line = [
        [point[1], point[0]]
        for point in geometry
    ]

    folium.PolyLine(
        line,
        weight=5
    ).add_to(route_map)

    for number, (_, row) in enumerate(route_locations.iterrows()):

        folium.Marker(
            [row["Y"], row["X"]],
            popup=row["Name"],
            tooltip=f"Stop {number}"
        ).add_to(route_map)

    st_folium(
        route_map,
        width=900,
        height=600
    )

else:

    st.info("Select properties and optimize route.")
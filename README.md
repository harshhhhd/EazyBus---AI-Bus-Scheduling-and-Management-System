# EazyBus: Smart Urban Transit and Route Optimizer

EazyBus is an intelligent transit management ecosystem designed to optimize public bus networks. By integrating machine learning with advanced optimization algorithms, the system transforms raw geographic data into structured transit hubs and automates complex driver scheduling. The current implementation is tailored for urban network data scale, using a dataset based on the Delhi Transport Corporation (DTC) infrastructure.

## Key Features

* **Spatial Hub Clustering**: Uses machine learning to group thousands of geographic coordinates into high-density transit hubs.
* **Intelligent Driver Scheduling**: Leverages evolutionary computing to generate optimized duty rosters, managing both continuous and split shifts.
* **Unified Admin Console**: A responsive web dashboard that synchronizes data changes instantly across analytics cards and interactive maps.
* **Asynchronous Execution**: Decouples heavy algorithmic computations from the user interface using a lightweight API gateway architecture.

## System Architecture

The application is built on a decoupled architecture split into three core layers:

1. **Frontend (User Interface)**: Built with native JavaScript and Tailwind CSS. It integrates Leaflet.js to handle high-performance map rendering of coordinates, cluster boundaries, and route lines.
2. **Gateway Server (Backend)**: A Node.js and Express server that exposes REST API endpoints, manages global state caching, and handles client requests.
3. **Compute Engine (Data Science)**: A Python engine that handles heavy mathematical workloads, including spatial clustering and schedule optimization, returning structured JSON payloads to the gateway.

## Algorithmic Core

### 1. Spatial Clustering (K-Means)
The system processes the geographic coordinates of 2,862 bus stops. The K-Means algorithm groups these stops into a variable number of high-density clusters ($K$), identifying the most logical center points for passenger interchanges and route networks.

### 2. Schedule Optimization (Genetic Algorithm)
Using an operational dataset of 1,948 drivers and 645 buses, the system runs an evolutionary algorithm to automate workforce deployment across three operating shifts. 
* **Linked Duties**: Continuous shifts where a driver remains assigned to a single route.
* **Unlinked Duties**: Split-shifts or multi-route schedules designed to maximize peak-hour coverage.
* **Mutation**: The algorithm applies mutation operators to swap and refine duty sequences, systematically discovering efficient combinations that eliminate coverage gaps and respect driver rest constraints.

## Tech Stack

* **Frontend**: JavaScript (ES6), Leaflet.js, Tailwind CSS, HTML5
* **Backend**: Node.js, Express
* **Data & Compute Engine**: Python, Pandas, Scikit-learn
* **Data Storage**: Structured CSV and JSON data stores

## Installation and Setup

### Prerequisites
* Node.js (v16.x or higher)
* Python (v3.9 or higher)

### 1. Clone the Repository
```bash
git clone [https://github.com/yourusername/eazybus.git](https://github.com/yourusername/eazybus.git)
cd eazybus
npm install
node server.js
pip install pandas scikit-learn
Open your browser and navigate to http://localhost:3000 (or the port specified in your server configuration) to access the management console.

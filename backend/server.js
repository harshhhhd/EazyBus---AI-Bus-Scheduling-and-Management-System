// backend/server.js

const express = require('express');
const cors = require('cors');
const path = require('path');

const app = express();
const PORT = 5000; // You can change this port as needed

// Middleware
app.use(cors());
app.use(express.json());
app.use(express.urlencoded({ extended: true }));

// Serve frontend (optional for later)
app.use(express.static(path.join(__dirname, '../frontend')));

// Basic route for testing
app.get('/', (req, res) => {
  res.send('Node.js Backend Server is Running 🚍');
});

// Start the server
app.listen(PORT, () => {
  console.log(`✅ Server started on http://localhost:${PORT}`);
});

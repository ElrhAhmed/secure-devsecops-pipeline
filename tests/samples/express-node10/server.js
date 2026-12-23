const express = require("express");

const app = express();
app.get("/", (request, response) => response.send("sample works"));
app.listen(process.env.PORT || 3000);

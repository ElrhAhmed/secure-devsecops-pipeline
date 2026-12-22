const http = require("http");
const ms = require("ms");

const port = process.env.PORT || 3000;
http.createServer((request, response) => response.end(ms(1000) && "sample works")).listen(port);

import { createServer } from "http";

const port = Number(process.env.PORT ?? 4000);
createServer((request, response) => response.end("sample works")).listen(port);

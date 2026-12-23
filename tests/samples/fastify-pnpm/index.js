import Fastify from "fastify";

const app = Fastify();
app.get("/", () => "sample works");
app.get("/health", () => ({ status: "healthy" }));
await app.listen({ host: "0.0.0.0", port: 3000 });

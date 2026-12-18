// Optional single-user demo database. No authentication, synthetic data only.
import { PGlite } from "@electric-sql/pglite";
import { vector } from "@electric-sql/pglite-pgvector";
import { PGLiteSocketServer } from "@electric-sql/pglite-socket";

const db = await PGlite.create({ extensions: { vector } });
const server = new PGLiteSocketServer({ db, host: "127.0.0.1", port: 55432 });
await server.start();
console.log("In-memory demo ready on 127.0.0.1:55432. Ctrl+C discards all data.");
process.on("SIGINT", async () => {
  await server.stop();
  await db.close();
});

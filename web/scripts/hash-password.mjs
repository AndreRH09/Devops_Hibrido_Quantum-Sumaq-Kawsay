// Lee la contraseña sin mostrarla y escribe su hash: npm run -s hash
import { randomBytes, scryptSync } from "node:crypto";
import { createInterface } from "node:readline";

const rl = createInterface({ input: process.stdin, output: process.stderr, terminal: process.stdin.isTTY });
if (process.stdin.isTTY) rl._writeToOutput = (s) => s.includes("Contraseña") && process.stderr.write("Contraseña: ");
rl.question("Contraseña: ", (password) => {
  rl.close();
  if (password.length < 12) {
    console.error("\nUsa al menos 12 caracteres");
    process.exit(1);
  }
  const salt = randomBytes(16);
  console.error();
  console.log(`${salt.toString("hex")}:${scryptSync(password, salt, 64).toString("hex")}`);
});

import { betterAuth } from "better-auth";
import { expo } from "@better-auth/expo";
import Database from "better-sqlite3";
import path from "node:path";

// One local file, no external database needed to run this. Point
// BETTER_AUTH_DB at a different path (or swap this for a Kysely/Postgres
// dialect) if that ever stops being true.
const dbPath = process.env.BETTER_AUTH_DB ?? path.join(__dirname, "..", "auth.db");

export const auth = betterAuth({
  database: new Database(dbPath),
  secret: process.env.BETTER_AUTH_SECRET,
  baseURL: process.env.BETTER_AUTH_URL ?? "http://localhost:8787",
  emailAndPassword: {
    enabled: true,
  },
  socialProviders: {
    google: {
      // Placeholders until real Google Cloud OAuth credentials are set in
      // .env - the button renders and the flow runs, it just can't
      // complete a real sign-in until these are replaced.
      clientId: process.env.GOOGLE_CLIENT_ID ?? "placeholder-google-client-id",
      clientSecret: process.env.GOOGLE_CLIENT_SECRET ?? "placeholder-google-client-secret",
    },
  },
  // The Expo dev server origin plus the app's own deep-link scheme (set in
  // mobile/app.json) - both need to be trusted for the mobile client's
  // requests and OAuth redirect to be accepted.
  trustedOrigins: ["breakitdown://", "http://localhost:8081", "http://localhost:19006"],
  plugins: [expo()],
});

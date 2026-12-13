// src/protocols.js
export const PROTOCOLS = [
  "body", "commands", "compliance", "governance", "history", "host",
  "identity", "intelligence", "knowledge", "memory", "personality",
  "portfolio", "presence", "router", "runtime", "schemas", "sources", "team",
].map((p) => p.charAt(0).toUpperCase() + p.slice(1) + "Protocol");

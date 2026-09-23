import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// base "./" so the built bundle works from any path, including a static host
// that is not the domain root.
export default defineConfig({ plugins: [react()], base: "./" });

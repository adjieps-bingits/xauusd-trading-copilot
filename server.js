import express from "express";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { GoogleGenAI } from "@google/genai";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const app = express();
app.use(express.json({ limit: "2mb" }));

const PORT = Number(process.env.PORT || 8080);

app.get("/api/health", (_req, res) => {
  res.json({
    ok: true,
    hasServerGeminiKey: Boolean(process.env.GEMINI_API_KEY),
    service: "xauusd-trading-copilot",
  });
});

app.post("/api/gemini", async (req, res) => {
  const apiKey = process.env.GEMINI_API_KEY || req.body?.apiKey;
  if (!apiKey) {
    return res.status(400).json({
      error:
        "GEMINI_API_KEY belum diset di environment Cloud Run atau Settings UI.",
    });
  }

  const prompt = String(req.body?.prompt || "").trim();
  const systemInstruction = String(req.body?.systemInstruction || "").trim();
  const model = String(req.body?.model || "gemini-2.5-flash");

  if (!prompt) {
    return res.status(400).json({ error: "Prompt kosong." });
  }

  try {
    const ai = new GoogleGenAI({ apiKey });
    const response = await ai.models.generateContent({
      model,
      contents: prompt,
      config: systemInstruction ? { systemInstruction } : undefined,
    });
    res.json({ text: response.text || "" });
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    res.status(500).json({ error: message });
  }
});

const distDir = path.join(__dirname, "dist");
app.use(express.static(distDir));
app.get("*", (_req, res) => {
  res.sendFile(path.join(distDir, "index.html"));
});

app.listen(PORT, "0.0.0.0", () => {
  console.log(`XAUUSD Copilot server listening on port ${PORT}`);
});

import { NextResponse } from "next/server";
import { createRequire } from "module";

export const runtime = "nodejs";
const require = createRequire(import.meta.url);

function sanitizeResumeText(input: string) {
  return input
    .replace(/\u0000/g, " ")
    .replace(/[^\x09\x0A\x0D\x20-\x7E]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

async function extractPdfText(buffer: ArrayBuffer) {
  const { PDFParse } = require("pdf-parse");
  const parser = new PDFParse({ data: Buffer.from(buffer) });
  const parsed = await parser.getText();
  await parser.destroy();
  const cleaned = sanitizeResumeText(String(parsed?.text || ""));
  if (cleaned.length < 40) {
    throw new Error("PDF has little/no selectable text. Export as text-based PDF (not scanned).");
  }
  return cleaned;
}

export async function POST(request: Request) {
  try {
    const formData = await request.formData();
    const file = formData.get("file");
    if (!(file instanceof File)) {
      return NextResponse.json({ error: "Missing file" }, { status: 400 });
    }

    const name = file.name.toLowerCase();
    const type = (file.type || "").toLowerCase();
    let text = "";

    if (name.endsWith(".pdf") || type.includes("pdf")) {
      text = await extractPdfText(await file.arrayBuffer());
    } else if (name.endsWith(".txt") || name.endsWith(".md") || name.endsWith(".rtf")) {
      text = sanitizeResumeText(await file.text());
    } else if (name.endsWith(".docx") || type.includes("wordprocessingml")) {
      return NextResponse.json(
        { error: "DOCX parsing is not supported yet. Please upload PDF/TXT." },
        { status: 400 }
      );
    } else {
      text = sanitizeResumeText(await file.text());
    }

    return NextResponse.json({ text });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Failed to parse resume";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}

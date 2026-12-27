
import { NextRequest, NextResponse } from "next/server";

const AGENT_URL = "http://127.0.0.1:8002/api/chat";

export async function POST(request: NextRequest) {
  try {
    const { messages, accessToken } = await request.json();

    if (!Array.isArray(messages) || messages.length === 0) {
      return NextResponse.json(
        { error: "Please provide a message." },
        { status: 400 }
      );
    }

    const response = await fetch(AGENT_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        messages,
        accessToken: accessToken ?? null,
      }),
    });

    // Handle errors returned by the Python agent.
    if (!response.ok) {
      let data: any = {};

      try {
        data = await response.json();
      } catch {
        // Response may not contain JSON.
      }

      return NextResponse.json(
        {
          error:
            typeof data.detail === "string"
              ? data.detail
              : "The Twiggy agent rejected the request.",
        },
        { status: response.status }
      );
    }

    const contentType =
      response.headers.get("content-type") ?? "";

    // Forward streaming responses directly to the browser.
    if (
      contentType.includes("application/x-ndjson") ||
      contentType.includes("application/ndjson")
    ) {
      return new Response(response.body, {
        status: response.status,
        headers: {
          "Content-Type": contentType,
          "Cache-Control": "no-cache, no-transform",
          "X-Accel-Buffering": "no",
        },
      });
    }

    // Handle normal JSON responses.
    const data = await response.json();

    return NextResponse.json({
      reply: data.reply,
      toolCalls: data.toolCalls ?? [],
    });
  } catch (error) {
    console.error("Twiggy Genie Chat API Error:", error);

    return NextResponse.json(
      {
        error: "Unable to reach the Twiggy agent. Check that it is running on port 8002.",
      },
      { status: 500 }
    );
  }
}

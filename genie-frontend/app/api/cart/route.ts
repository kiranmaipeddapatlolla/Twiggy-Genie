import { NextRequest, NextResponse } from "next/server";

const BACKEND_URL = "http://127.0.0.1:8000";

export async function GET(request: NextRequest) {
  try {
    const accessToken =
      request.headers
        .get("authorization")
        ?.replace(/^Bearer\s+/i, "") ||
      request.nextUrl.searchParams.get("accessToken");

    if (!accessToken) {
      return NextResponse.json(
        { error: "Please log in to view your cart." },
        { status: 401 }
      );
    }

    const response = await fetch(`${BACKEND_URL}/api/cart`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${accessToken}`,
        Accept: "application/json",
      },
      cache: "no-store",
    });

    const responseText = await response.text();

    let data: any = {};

    try {
      data = responseText ? JSON.parse(responseText) : {};
    } catch {
      return NextResponse.json(
        { error: "Invalid response from the cart server." },
        { status: 502 }
      );
    }

    if (!response.ok) {
      return NextResponse.json(
        { error: data.detail || data.error || "Unable to load cart." },
        { status: response.status }
      );
    }

    return NextResponse.json(data);
  } catch (error) {
    console.error("Cart API GET error:", error);

    return NextResponse.json(
      { error: "Unable to connect to the Commerce API on port 8000." },
      { status: 500 }
    );
  }
}


import { NextRequest, NextResponse } from "next/server";

export async function GET(request: NextRequest) {
  try {
    const token = request.headers.get("authorization");

    if (!token) {
      return NextResponse.json(
        { detail: "Authorization token is required." },
        { status: 401 }
      );
    }

    const response = await fetch("http://127.0.0.1:8000/api/me", {
      method: "GET",
      headers: {
        Authorization: token,
      },
      cache: "no-store",
    });

    const data = await response.json();

    return NextResponse.json(data, {
      status: response.status,
    });
  } catch {
    return NextResponse.json(
      { detail: "Unable to connect to the backend server." },
      { status: 500 }
    );
  }
}

"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";

type Message = {
  role: "user" | "assistant";
  text: string;
};

const categories = [
  { emoji: "🍕", name: "Pizza" },
  { emoji: "🍔", name: "Burgers" },
  { emoji: "🥗", name: "Healthy" },
  { emoji: "🍜", name: "Noodles" },
  { emoji: "🍛", name: "Indian" },
  { emoji: "🍰", name: "Desserts" },
];

export default function Home() {
  const router = useRouter();

  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      text: "Hi! Welcome to Twiggy Genie 🍔 Tell me what you'd like to eat today!",
    },
  ]);

  // Check login status when homepage loads
  useEffect(() => {
    setIsLoggedIn(!!localStorage.getItem("accessToken"));
  }, []);

  // Logout
  function handleLogout() {
    localStorage.removeItem("accessToken");
    setIsLoggedIn(false);
    router.push("/");
  }

  // Replace the text of the last (assistant) bubble
  function setReply(text: string) {
    setMessages((previous) => [
      ...previous.slice(0, -1),
      { role: "assistant", text },
    ]);
  }

  async function sendMessage() {
    const userMessage = message.trim();

    if (!userMessage || loading) return;

    const updatedMessages: Message[] = [
      ...messages,
      { role: "user", text: userMessage },
    ];

    // Empty assistant bubble that the reply will fill
    setMessages([...updatedMessages, { role: "assistant", text: "" }]);
    setMessage("");
    setLoading(true);

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          messages: updatedMessages.map((item) => ({
            role: item.role,
            content: item.text,
          })),
          accessToken: localStorage.getItem("accessToken"),
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(
          errorData.error || errorData.detail || "Unable to contact AI."
        );
      }

      const contentType = response.headers.get("content-type") || "";

      // Normal JSON reply (database results and order actions)
      if (!contentType.includes("application/x-ndjson")) {
        const data = await response.json();
        setReply(data.reply || "I couldn't generate a response.");
        return;
      }

      // Streaming reply
      if (!response.body) {
        throw new Error("AI response stream is unavailable.");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();

      let buffer = "";
      let assistantText = "";
      let receivedDone = false;

      const processLine = (line: string) => {
        if (!line.trim()) return;

        const event = JSON.parse(line);

        if (event.type === "token") {
          assistantText += event.text || "";
          setReply(assistantText);
        } else if (event.type === "done") {
          receivedDone = true;
          // The final reply may differ from the streamed text
          setReply(event.reply || assistantText);
        } else if (event.type === "error") {
          throw new Error(event.detail || "The AI response stream failed.");
        }
      };

      try {
        while (true) {
          const { value, done } = await reader.read();

          if (done) break;

          buffer += decoder.decode(value, { stream: true });

          const lines = buffer.split("\n");
          buffer = lines.pop() || "";
          lines.forEach(processLine);
        }

        processLine(buffer + decoder.decode());

        if (!receivedDone) {
          throw new Error("The AI stream ended unexpectedly.");
        }
      } finally {
        reader.releaseLock();
      }
    } catch (error) {
      const errorMessage =
        error instanceof Error ? error.message : "Something went wrong.";

      setReply(`Sorry! ${errorMessage}`);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="min-h-screen bg-[#fffaf5] text-gray-800">

      {/* NAVIGATION */}
      <header className="sticky top-0 z-50 border-b border-orange-100 bg-white/95 px-5 py-4 shadow-sm backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between">

          <button
            onClick={() => router.push("/")}
            className="text-2xl font-extrabold text-orange-600"
          >
            🍔 Twiggy Genie
          </button>

          <nav className="hidden items-center gap-7 text-sm font-semibold md:flex">
            <button
              onClick={() => router.push("/")}
              className="text-orange-600"
            >
              Home
            </button>

            <button onClick={() => router.push("/orders")}>
              My Orders
            </button>

            <button onClick={() => router.push("/cart")}>
              Cart
            </button>

            <button onClick={() => router.push("/profile")}>
              Profile
            </button>
          </nav>

          {/* AUTHENTICATION BUTTONS */}
          <div className="flex gap-2">
            {isLoggedIn ? (
              <button
                onClick={handleLogout}
                className="rounded-full bg-red-500 px-4 py-2 text-sm font-semibold text-white hover:bg-red-600"
              >
                Logout
              </button>
            ) : (
              <>
                <button
                  onClick={() => router.push("/login")}
                  className="rounded-full border border-orange-500 px-4 py-2 text-sm font-semibold text-orange-600 hover:bg-orange-50"
                >
                  Login
                </button>

                <button
                  onClick={() => router.push("/register")}
                  className="rounded-full bg-orange-500 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-600"
                >
                  Sign Up
                </button>
              </>
            )}
          </div>
        </div>
      </header>

      {/* HERO COVER */}
      <section className="overflow-hidden bg-gradient-to-br from-[#fff0df] via-[#fff8ef] to-[#f4e8ff]">
        <div className="mx-auto grid max-w-7xl items-center gap-10 px-6 py-16 md:grid-cols-2 md:py-24">

          <div>
            <span className="inline-block rounded-full bg-orange-100 px-5 py-2 text-sm font-bold text-orange-700">
              ✨ YOUR SMART AI FOOD ASSISTANT
            </span>

            <h1 className="mt-6 text-5xl font-extrabold leading-tight text-gray-900 md:text-6xl">
              Cravings?
              <br />
              <span className="text-orange-500">Meet Your</span>
              <br />
              Food Genie!
            </h1>

            <p className="mt-6 max-w-lg text-lg leading-8 text-gray-600">
              Delicious food, smarter choices. Tell Twiggy Genie what
              you're craving and discover meals that match your taste,
              budget and dietary preferences.
            </p>

            <div className="mt-8 flex flex-wrap gap-4">
              <button
                onClick={() =>
                  document.getElementById("genie-chat")?.scrollIntoView({
                    behavior: "smooth",
                  })
                }
                className="rounded-full bg-orange-500 px-8 py-4 font-bold text-white shadow-lg shadow-orange-200 transition hover:-translate-y-1 hover:bg-orange-600"
              >
                Explore Food with Genie →
              </button>

              <button
                onClick={() =>
                  router.push(isLoggedIn ? "/profile" : "/register")
                }
                className="rounded-full border-2 border-orange-400 px-8 py-4 font-bold text-orange-700 transition hover:bg-orange-50"
              >
                {isLoggedIn ? "My Profile" : "Get Started"}
              </button>
            </div>

            <div className="mt-9 flex flex-wrap gap-6 text-sm font-medium text-gray-600">
              <span>✓ Smart recommendations</span>
              <span>✓ Allergy aware</span>
              <span>✓ Budget friendly</span>
            </div>
          </div>

          {/* FOOD ILLUSTRATION */}
          <div className="relative flex min-h-[350px] items-center justify-center">
            <div className="absolute h-72 w-72 rounded-full bg-orange-200/60 blur-2xl md:h-96 md:w-96" />

            <div className="relative grid grid-cols-2 gap-4">
              <div className="flex h-40 w-40 rotate-[-6deg] flex-col items-center justify-center rounded-[35px] bg-white text-center shadow-xl md:h-48 md:w-48">
                <span className="text-7xl md:text-8xl">🍔</span>
                <span className="mt-2 font-bold text-orange-600">Burger Love</span>
              </div>

              <div className="mt-10 flex h-40 w-40 rotate-[7deg] flex-col items-center justify-center rounded-[35px] bg-white text-center shadow-xl md:h-48 md:w-48">
                <span className="text-7xl md:text-8xl">🍕</span>
                <span className="mt-2 font-bold text-orange-600">Pizza Time</span>
              </div>

              <div className="flex h-40 w-40 rotate-[5deg] flex-col items-center justify-center rounded-[35px] bg-white text-center shadow-xl md:h-48 md:w-48">
                <span className="text-7xl md:text-8xl">🥗</span>
                <span className="mt-2 font-bold text-orange-600">Fresh & Healthy</span>
              </div>

              <div className="mt-[-5px] flex h-40 w-40 rotate-[-5deg] flex-col items-center justify-center rounded-[35px] bg-white text-center shadow-xl md:h-48 md:w-48">
                <span className="text-7xl md:text-8xl">🍜</span>
                <span className="mt-2 font-bold text-orange-600">Tasty Meals</span>
              </div>
            </div>

            <div className="absolute right-0 top-2 rounded-2xl bg-white px-4 py-3 shadow-lg">
              <span className="font-bold text-orange-600">✨ AI Powered</span>
            </div>
          </div>
        </div>
      </section>

      {/* CATEGORIES */}
      <section className="mx-auto max-w-7xl px-6 py-14">
        <div className="text-center">
          <p className="font-bold text-orange-500">EXPLORE YOUR TASTE</p>
          <h2 className="mt-2 text-3xl font-extrabold">
            What are you craving?
          </h2>
        </div>

        <div className="mt-9 grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-6">
          {categories.map((category) => (
            <button
              key={category.name}
              onClick={() => {
                setMessage(`${category.name} food`);
                document.getElementById("genie-chat")?.scrollIntoView({
                  behavior: "smooth",
                });
              }}
              className="rounded-2xl border border-orange-100 bg-white p-5 text-center shadow-sm transition hover:-translate-y-1 hover:border-orange-400 hover:shadow-lg"
            >
              <span className="text-5xl">{category.emoji}</span>
              <p className="mt-3 font-bold">{category.name}</p>
            </button>
          ))}
        </div>
      </section>

      {/* CHAT AND CART */}
      <section
        id="genie-chat"
        className="mx-auto grid max-w-7xl gap-8 px-6 py-12 lg:grid-cols-3"
      >
        <div className="lg:col-span-2">

          <div className="mb-6">
            <p className="font-bold text-orange-500">
              YOUR PERSONAL FOOD ASSISTANT
            </p>

            <h2 className="mt-2 text-3xl font-extrabold">
              Chat with Twiggy Genie ✨
            </h2>

            <p className="mt-2 text-gray-500">
              Describe your cravings and let Genie find your perfect meal.
            </p>
          </div>

          <div className="flex h-[450px] flex-col rounded-3xl border border-orange-100 bg-white p-5 shadow-lg">

            <div className="mb-4 flex items-center gap-3 border-b pb-4">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-orange-100 text-2xl">
                🍔
              </div>
              <div>
                <h3 className="font-bold">Twiggy Genie</h3>
                <p className="text-xs text-green-600">Your AI Food Assistant</p>
              </div>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto">
              {messages.map((item, index) =>
                item.text ? (
                  <div
                    key={index}
                    className={`flex ${
                      item.role === "user" ? "justify-end" : "justify-start"
                    }`}
                  >
                    <div
                      className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-3 ${
                        item.role === "user"
                          ? "bg-orange-500 text-white"
                          : "bg-orange-50 text-gray-800"
                      }`}
                    >
                      {item.text}
                    </div>
                  </div>
                ) : null
              )}

              {loading && !messages[messages.length - 1].text && (
                <p className="text-sm text-orange-500">
                  Genie is thinking... ✨
                </p>
              )}
            </div>

            <div className="mt-4 flex gap-2 border-t pt-4">
              <input
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") sendMessage();
                }}
                placeholder="Ask Genie about food..."
                disabled={loading}
                className="min-w-0 flex-1 rounded-xl border px-4 py-3 outline-none focus:border-orange-500"
              />

              <button
                onClick={sendMessage}
                disabled={loading || !message.trim()}
                className="rounded-xl bg-orange-500 px-6 py-3 font-bold text-white hover:bg-orange-600 disabled:bg-gray-300"
              >
                Send
              </button>
            </div>
          </div>

          <div className="mt-6">
            <h3 className="mb-3 font-bold">Try asking Genie</h3>

            <div className="flex flex-wrap gap-3">
              {[
                "Vegetarian food under ₹300",
                "Jain-friendly meals",
                "Spicy food",
                "Food without peanuts",
              ].map((suggestion) => (
                <button
                  key={suggestion}
                  onClick={() => setMessage(suggestion)}
                  className="rounded-full border border-orange-200 bg-white px-4 py-2 text-sm hover:bg-orange-50"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* CART PANEL */}
        <aside>
          <div className="rounded-3xl border border-orange-100 bg-white p-6 shadow-lg">
            <h2 className="text-xl font-extrabold">🛒 Your Cart</h2>

            <p className="mt-2 text-sm text-gray-500">
              Your selected food will appear here.
            </p>

            <div className="my-6 rounded-2xl bg-orange-50 p-5">
              <p className="font-bold">Your cart is empty 🍽️</p>

              <p className="mt-2 text-sm text-gray-500">
                Ask Genie to find food and add dishes to your cart.
              </p>
            </div>

            <div className="flex justify-between border-t pt-4 font-bold">
              <span>Total</span>
              <span>₹0</span>
            </div>

            <button
              onClick={() => router.push("/cart")}
              className="mt-5 w-full rounded-xl bg-orange-500 py-3 font-bold text-white hover:bg-orange-600"
            >
              View Cart
            </button>
          </div>

          <div className="mt-6 rounded-3xl bg-gradient-to-br from-orange-500 to-orange-600 p-6 text-white shadow-lg">
            <h3 className="text-xl font-extrabold">Meet your Genie ✨</h3>

            <ul className="mt-5 space-y-4 text-sm">
              <li>✓ Smart food recommendations</li>
              <li>✓ Dietary preference protection</li>
              <li>✓ Allergen-aware ordering</li>
              <li>✓ Order tracking</li>
              <li>✓ Budget-friendly meals</li>
            </ul>
          </div>
        </aside>
      </section>

      {/* FOOTER */}
      <footer className="mt-10 bg-gray-900 px-6 py-10 text-center text-white">
        <h2 className="text-2xl font-extrabold text-orange-400">
          🍔 Twiggy Genie
        </h2>

        <p className="mt-3 text-sm text-gray-300">
          Your AI-powered food ordering assistant.
        </p>

        <div className="mt-5 flex justify-center gap-6 text-sm text-gray-300">
          <button onClick={() => router.push("/orders")}>My Orders</button>
          <button onClick={() => router.push("/profile")}>Profile</button>

          {isLoggedIn ? (
            <button onClick={handleLogout}>Logout</button>
          ) : (
            <button onClick={() => router.push("/login")}>Login</button>
          )}
        </div>

        <p className="mt-7 text-xs text-gray-500">
          © 2026 Twiggy Genie. All rights reserved.
        </p>
      </footer>
    </main>
  );
}
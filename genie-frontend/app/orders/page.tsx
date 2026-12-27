
"use client";

import { useEffect, useState } from "react";

type OrderItem = {
  dish_id: string;
  dish_name: string;
  quantity: number;
  price: number;
  line_total: number;
};

type Order = {
  order_id: number;
  total_amount: number;
  delivery_address: string;
  status: string;
  created_at: string;
  items?: OrderItem[];
};

export default function OrdersPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [activeOrder, setActiveOrder] = useState<number | null>(null);

  async function loadOrders() {
    setLoading(true);
    setError("");

    try {
      const token = localStorage.getItem("accessToken");

      if (!token) {
        setError("Please log in to view your orders.");
        return;
      }

      const response = await fetch("http://127.0.0.1:8000/api/orders", {
        headers: {
          Authorization: `Bearer ${token}`,
        },
        cache: "no-store",
      });

      if (!response.ok) {
        throw new Error("Unable to load your orders.");
      }

      const data = await response.json();

      const orderDetails = await Promise.all(
        (data.orders || []).map(async (order: Order) => {
          const detailResponse = await fetch(
            `http://127.0.0.1:8000/api/orders/${order.order_id}`,
            {
              headers: {
                Authorization: `Bearer ${token}`,
              },
              cache: "no-store",
            }
          );

          if (!detailResponse.ok) return order;

          const detail = await detailResponse.json();

          return {
            ...order,
            ...detail,
            items: detail.items || [],
          };
        })
      );

      setOrders(orderDetails);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Something went wrong."
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadOrders();
  }, []);

  async function trackOrder(orderId: number) {
    setActiveOrder(orderId);
    setError("");
    setMessage("");

    try {
      const token = localStorage.getItem("accessToken");

      if (!token) {
        throw new Error("Please log in first.");
      }

      const response = await fetch(
        `http://127.0.0.1:8000/api/orders/${orderId}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
          cache: "no-store",
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to track order.");
      }

      const updatedOrder = data.order || data;

      setOrders((previous) =>
        previous.map((order) =>
          order.order_id === orderId
            ? { ...order, ...updatedOrder }
            : order
        )
      );

      setMessage(
        `Order #${orderId} current status: ${updatedOrder.status}`
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Tracking failed."
      );
    } finally {
      setActiveOrder(null);
    }
  }

  async function cancelOrder(orderId: number) {
    const confirmed = window.confirm(
      `Are you sure you want to cancel order ${orderId}?`
    );

    if (!confirmed) return;

    setActiveOrder(orderId);
    setError("");
    setMessage("");

    try {
      const token = localStorage.getItem("accessToken");

      if (!token) {
        throw new Error("Please log in first.");
      }

      const response = await fetch(
        `http://127.0.0.1:8000/api/orders/${orderId}/cancel`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Unable to cancel this order."
        );
      }

      setMessage(data.message || `Order #${orderId} cancelled successfully.`);

      await loadOrders();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Cancellation failed."
      );
    } finally {
      setActiveOrder(null);
    }
  }

  const statusColors: Record<string, string> = {
    PLACED: "#2563eb",
    ACCEPTED: "#0891b2",
    PREPARING: "#d97706",
    OUT_FOR_DELIVERY: "#7c3aed",
    DELIVERED: "#16a34a",
    CANCELLED: "#dc2626",
  };

  return (
    <main
      style={{
        maxWidth: "900px",
        margin: "40px auto",
        padding: "20px",
        fontFamily: "Arial, sans-serif",
      }}
    >
      <h1 style={{ fontSize: "30px", fontWeight: "bold" }}>
        My Orders
      </h1>

      <p style={{ color: "#666", marginBottom: "20px" }}>
        View your previous orders and delivery status.
      </p>

      <button
        onClick={loadOrders}
        disabled={loading}
        style={{
          padding: "10px 18px",
          background: "#6d28d9",
          color: "white",
          border: "none",
          borderRadius: "8px",
          cursor: "pointer",
          marginBottom: "20px",
        }}
      >
        {loading ? "Refreshing..." : "Refresh Orders"}
      </button>

      {message && (
        <p
          style={{
            background: "#dcfce7",
            color: "#166534",
            padding: "12px",
            borderRadius: "8px",
            marginBottom: "15px",
          }}
        >
          {message}
        </p>
      )}

      {error && (
        <p style={{ color: "red", marginBottom: "15px" }}>
          {error}
        </p>
      )}

      {loading && <p>Loading your orders...</p>}

      {!loading && !error && orders.length === 0 && (
        <p>You have not placed any orders yet.</p>
      )}

      {!loading &&
        orders.map((order) => (
          <section
            key={order.order_id}
            style={{
              border: "1px solid #ddd",
              borderRadius: "12px",
              padding: "20px",
              marginBottom: "20px",
              background: "white",
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                flexWrap: "wrap",
                gap: "10px",
              }}
            >
              <h2 style={{ fontSize: "20px", fontWeight: "bold" }}>
                Order #{order.order_id}
              </h2>

              <span
                style={{
                  color: statusColors[order.status] || "#333",
                  fontWeight: "bold",
                }}
              >
                {order.status.replaceAll("_", " ")}
              </span>
            </div>

            <p>
              <strong>Total:</strong> ₹
              {Number(order.total_amount).toFixed(2)}
            </p>

            <p>
              <strong>Delivery address:</strong>{" "}
              {order.delivery_address}
            </p>

            <p>
              <strong>Date:</strong>{" "}
              {new Date(order.created_at).toLocaleString()}
            </p>

            <h3 style={{ marginTop: "15px", fontWeight: "bold" }}>
              Ordered Items
            </h3>

            {order.items?.map((item, index) => (
              <p key={`${item.dish_id}-${index}`}>
                {item.quantity} x {item.dish_name} — ₹
                {Number(item.line_total).toFixed(2)}
              </p>
            ))}

            <div
              style={{
                display: "flex",
                gap: "10px",
                flexWrap: "wrap",
                marginTop: "20px",
              }}
            >
              <button
                onClick={() => trackOrder(order.order_id)}
                disabled={activeOrder !== null}
                style={{
                  padding: "10px 18px",
                  background: "#2563eb",
                  color: "white",
                  border: "none",
                  borderRadius: "8px",
                  cursor: "pointer",
                }}
              >
                {activeOrder === order.order_id
                  ? "Please wait..."
                  : "Track Order"}
              </button>

              {(order.status === "PLACED" ||
                order.status === "ACCEPTED") && (
                <button
                  onClick={() => cancelOrder(order.order_id)}
                  disabled={activeOrder !== null}
                  style={{
                    padding: "10px 18px",
                    background: "#dc2626",
                    color: "white",
                    border: "none",
                    borderRadius: "8px",
                    cursor: "pointer",
                  }}
                >
                  Cancel Order
                </button>
              )}
            </div>
          </section>
        ))}
    </main>
  );
}

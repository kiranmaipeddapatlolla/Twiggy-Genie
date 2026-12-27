# Twiggy Genie – System Architecture

## 1. Project Overview

Twiggy Genie is an AI-powered food delivery agent that helps users discover food based on their budget, dietary preferences, allergies, cuisine preferences, and spice levels. Users can explore restaurants, view menus, manage carts, place orders, and track their orders.

## 2. Technology Stack

- **Frontend:** Next.js, React, TypeScript
- **Backend API:** Python, FastAPI
- **AI Agent:** Python, Ollama (Llama 3.2)
- **Tool Integration:** Model Context Protocol (MCP)
- **Database:** MariaDB through XAMPP
- **Authentication:** Token-based authentication
- **Version Control:** Git and GitHub

## 3. System Architecture

The system consists of five main layers:

1. **Frontend Layer:** The Next.js application provides the chat interface, restaurant and dish results, user account pages, and shopping cart.
2. **API Layer:** FastAPI handles user registration, login, profiles, restaurants, menus, carts, and orders.
3. **AI Agent Layer:** The Python AI agent uses Ollama to understand user requests and coordinate the required operations.
4. **MCP Layer:** The MCP server exposes tools that allow the AI agent to interact with the commerce services.
5. **Database Layer:** MariaDB stores user information, restaurant and dish data, authentication tokens, carts, and order information.

## 4. Request Flow

1. The user enters a food-related request through the Next.js chat interface.
2. The frontend sends the request to the Next.js API route.
3. The API route forwards the request to the Python AI agent.
4. The AI agent uses Ollama to understand the request and determine the required tools.
5. The AI agent communicates with the MCP server.
6. MCP tools interact with the commerce backend and database.
7. The results are returned to the AI agent.
8. The AI agent generates a response and sends it back to the frontend.

## 5. MCP Tools

The MCP server provides tools for operations such as:

- Searching restaurants
- Retrieving restaurant menus
- Adding items to the cart
- Viewing the cart
- Previewing an order
- Placing an order

## 6. Security

- User authentication uses access tokens.
- Passwords are stored using secure password hashing.
- MCP access tokens are validated using token hashes.
- Environment variables are used for database configuration.
- Sensitive environment files are excluded from Git.

## 7. Future Enhancements

- Cloud deployment of all application services.
- Integration with real restaurant and delivery APIs.
- Improved AI recommendations and personalization.
- Production-grade monitoring and scalability.
- Additional payment and delivery integrations.
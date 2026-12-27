\# Twiggy Genie – AI-Powered Food Delivery Agent



\## Project Overview



Twiggy Genie is an AI-powered food delivery agent designed to help users discover restaurants, search for dishes, manage their food carts, and place orders through a conversational chat interface.



The system uses AI, APIs, and Model Context Protocol (MCP) to connect the frontend with backend food delivery services.



\## Key Features



\- User registration and login

\- User profile management

\- AI-powered conversational food search

\- Restaurant and dish discovery

\- Vegetarian and dietary preference filtering

\- Allergen-aware food recommendations

\- Budget-based food search

\- Shopping cart management

\- Order preview and placement

\- Order tracking and cancellation

\- Chat history



\## Technology Stack



| Component | Technology |

|---|---|

| Frontend | Next.js, React, TypeScript |

| Backend | Python, FastAPI |

| AI Model | Ollama, Llama 3.2 |

| Agent Communication | Model Context Protocol (MCP) |

| Database | XAMPP MariaDB |

| API Testing | Swagger UI |

| Version Control | Git and GitHub |



\## System Architecture



1\. \*\*Frontend:\*\* Provides the user interface and conversational chat experience.

2\. \*\*Backend:\*\* Handles authentication, restaurant data, dishes, carts, and orders.

3\. \*\*AI Agent:\*\* Processes user requests and coordinates the required tools.

4\. \*\*MCP Server:\*\* Exposes food delivery operations as tools for the AI agent.

5\. \*\*Database:\*\* Stores user, restaurant, dish, cart, and order information.



\## Project Structure



```text

Twiggy\_Genie/

│

├── backend/

│   ├── main.py

│   ├── agent.py

│   ├── database.py

│   ├── allergens.py

│   └── requirements.txt

│

├── mcp\_server/

│   └── server.py

│

├── genie-frontend/

│   ├── app/

│   ├── components/

│   └── package.json

│

├── dataset/

│   ├── restaurants.json

│   ├── dishes.json

│   └── intents.json

│

├── tests/

├── .gitignore

└── README.md

```



\## Project Objectives



\- Make food discovery easier through conversational AI.

\- Provide personalized food recommendations.

\- Support dietary restrictions and allergen filtering.

\- Simplify cart management and online food ordering.

\- Demonstrate integration of AI agents with MCP tools and REST APIs.



\## Current Development Status



The project has been developed and tested locally. The GitHub repository contains the committed source code.



\*\*Note:\*\* Public deployment and production hosting must be configured separately. Local services such as Ollama, the database, backend, and MCP server are not automatically available through the GitHub repository.



\## Future Enhancements



\- Cloud deployment of frontend and backend services.

\- Online payment gateway integration.

\- Restaurant partner integration.

\- Improved recommendation system.

\- Production-ready order management.



\## Author



Twiggy Genie – AI-Powered Food Delivery Agent






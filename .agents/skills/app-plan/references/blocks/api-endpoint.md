# API endpoint

- **Use it for** one HTTP endpoint. A changed contract is two blocks under their own `###` headings (`design.md`, "Side by side"); a whole API is an `openapi-spec`.
- **Fields:** `method` (required: `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, `OPTIONS`), `path` (required, 1–500), `summary` (400, plain text; `dataSummary` in MDX), `description` (20000, markdown), `auth` (200), `deprecated` (boolean), `change` (`added`, `modified`, `removed`, `renamed`), `params` (60 items), `request`, `responses` (40 items). Each param: `name` (required, 1–160), `in` (required: `path`, `query`, `header`, `body`), `type` (120), `required` (boolean), `description` (1000, plain text), `change`, `was` (400). `request`: `contentType` (160), `example` (20000). Each response: `status` (required, 1–40), `description` (1000, plain text), `example` (20000), `change`.
- **JSON form** (unverified):

```json
{
  "id": "s2-endpoint",
  "type": "api-endpoint",
  "data": {
    "method": "POST",
    "path": "/v1/orders",
    "summary": "Create an order",
    "description": "🔧 **Idempotent:** a retry with the same key returns the first order.",
    "auth": "Bearer token",
    "params": [{ "name": "Idempotency-Key", "in": "header", "type": "string", "required": true, "change": "added" }],
    "responses": [{ "status": "201", "description": "Created" }, { "status": "409", "description": "The key was reused with a different body" }]
  }
}
```

- **MDX form** (lint); the description is the markdown between the tags:

```mdx
<Endpoint id="example-api-endpoint" method="POST" path="/v1/messages" dataSummary="Create a message" auth="Bearer token" params={[
  {
    "name": "idempotency-key",
    "in": "header",
    "type": "string"
  },
  {
    "name": "model",
    "in": "body",
    "type": "string",
    "required": true,
    "description": "Model id."
  }
]} request={{
  "contentType": "application/json",
  "example": "{ \"model\": \"<model id>\", \"messages\": [] }"
}} responses={[
  {
    "status": "200",
    "description": "OK",
    "example": "{ \"id\": \"msg_1\" }"
  },
  {
    "status": "429",
    "description": "Rate limited"
  }
]}>

Creates a message and returns the assistant response.

</Endpoint>
```

- **In the design**, the description opens with its glyph and a bold lead-in; what a change added, altered or renamed is `change` and `was`, never a word in a description.

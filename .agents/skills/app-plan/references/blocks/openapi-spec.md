# OpenAPI spec

- **Use it for** a whole API (`design.md`, "From content to block"). One endpoint is an `api-endpoint`.
- **Fields:** `spec` (required, 400000: a complete OpenAPI 3 or Swagger 2 document, as a JSON string), `title` (200; `dataTitle` in MDX).
- **JSON form** (unverified):

```json
{ "id": "s2-api", "type": "openapi-spec", "data": { "spec": "{\"openapi\": \"3.0.0\", \"info\": {\"title\": \"Orders API\", \"version\": \"1.0.0\"}, \"paths\": {\"/v1/orders\": {\"post\": {\"summary\": \"Create an order\", \"responses\": {\"201\": {\"description\": \"Created\"}}}}}}" } }
```

- **MDX form** (catalogue):

```mdx
<OpenApi
  id="example-openapi-spec"
  dataTitle="Messages API"
  spec={
    '{\n  "openapi": "3.0.0",\n  "info": { "title": "Messages API", "version": "1.0.0" },\n  "paths": {\n    "/v1/messages": {\n      "post": {\n        "summary": "Create a message",\n        "responses": { "200": { "description": "OK" } }\n      }\n    }\n  }\n}'
  }
/>
```

- **In the design**, `dataTitle` is left out (`blocks.md`, "Every block").

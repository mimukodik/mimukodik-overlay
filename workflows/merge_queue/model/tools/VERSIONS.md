# TLC runtime

Copy or download the two release assets into this directory. The runner verifies both pins before starting Java 17 with `mise exec java@zulu-17`, one TLC worker and a per-config wall timeout. The pins match the Porta BER-1890 sandbox model.

| Artifact | Source | SHA-256 |
|---|---|---|
| tla2tools.jar | [TLA+ v1.8.0 rolling release, commit dc6a944429fe3e26104d38f9ff792d2d5d83f307](https://github.com/tlaplus/tlaplus/releases/tag/v1.8.0) | `c57d4d7bbee3ed2c89c32cb9c60cac728f751e80e2570bc4b7368ae39291fc21` |
| CommunityModules-deps.jar | [CommunityModules 202610262215](https://github.com/tlaplus/CommunityModules/releases/tag/202610262215) | `1c77d512e73ae9fde27103bee9115898fc9d62bea3a99313aeb5eb14c6284af6` |

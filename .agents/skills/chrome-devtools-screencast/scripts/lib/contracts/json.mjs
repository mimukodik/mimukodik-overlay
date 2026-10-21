// packages/contracts/src/json/index.ts
import { parseJson, parseJsonWithText, fieldPath } from "./json/parser.mjs";
import {
  canonicalJsonText,
  canonicalJsonBytes,
  canonicalOriginalJsonText,
  canonicalOriginalJsonBytes,
  canonicalJsonWithText
} from "./json/canonical.mjs";
import { isJsonValue, isOriginalJsonValue } from "./json/value.mjs";
import { decodeUtf8, encodeUtf8 } from "./json/utf8.mjs";
import {
  originalTextFromPoints,
  originalTextPoints,
  originalTextUtf8,
  originalTextIdentity,
  isOriginalText,
  originalKeyGet,
  originalKeyHas,
  joinOriginalText,
  quoteOriginalText,
  originalFieldPath
} from "./json/text.mjs";
import { decodeOriginalJsonInput, detectJsonEncoding } from "./json/input.mjs";
import {
  stringCursor,
  originalCursor,
  stringTextPolicy,
  originalTextPolicy
} from "./json/cursor.mjs";
import { projectOriginalJsonUtf8 } from "./json/projection.mjs";
export {
  canonicalJsonBytes,
  canonicalJsonText,
  canonicalJsonWithText,
  canonicalOriginalJsonBytes,
  canonicalOriginalJsonText,
  decodeOriginalJsonInput,
  decodeUtf8,
  detectJsonEncoding,
  encodeUtf8,
  fieldPath,
  isJsonValue,
  isOriginalJsonValue,
  isOriginalText,
  joinOriginalText,
  originalCursor,
  originalFieldPath,
  originalKeyGet,
  originalKeyHas,
  originalTextFromPoints,
  originalTextIdentity,
  originalTextPoints,
  originalTextPolicy,
  originalTextUtf8,
  parseJson,
  parseJsonWithText,
  projectOriginalJsonUtf8,
  quoteOriginalText,
  stringCursor,
  stringTextPolicy
};

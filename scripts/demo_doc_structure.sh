#!/bin/bash
# Demo script for Issue #2: Document Structure Detection
# Tests the doc_structure node with a sample document

set -e

API_URL="http://localhost:8000/api/v1/process"

echo "=========================================="
echo "Demo: Document Structure Detection (#2)"
echo "=========================================="
echo ""

# Sample document with various structural elements
DOC_TEXT="# Annual Financial Report 2025

This document provides an overview of our financial performance.

## Revenue Summary

Our key achievements include:
- Increased revenue by 25%
- Expanded into 3 new markets
- Reduced operational costs by 15%

The growth was driven by strong product sales and improved efficiency.

## Future Outlook

> We remain optimistic about continued growth in the coming year.

### Action Items

1. Finalize Q1 budget
2. Launch marketing campaign
3. Hire additional staff

For more details, contact the finance team."

# Create JSON payload
PAYLOAD=$(cat <<EOF
{
  "message": "Extract the document structure",
  "context": {
    "task": "doc_structure",
    "text": $(echo "$DOC_TEXT" | jq -Rs .),
    "mode": "fast",
    "language": "en",
    "detail_level": "medium"
  }
}
EOF
)

echo "Sending request to: $API_URL"
echo ""
echo "Document excerpt:"
echo "# Annual Financial Report 2025"
echo "..."
echo ""

# Make request with timeout
echo "Calling API..."
RESPONSE=$(curl -s -X POST "$API_URL" \
  -H "Content-Type: application/json" \
  -d "$PAYLOAD" \
  --max-time 30)

# Check if response contains error
if echo "$RESPONSE" | jq -e '.error' > /dev/null 2>&1; then
  echo "❌ Error:"
  echo "$RESPONSE" | jq '.error'
  exit 1
fi

# Extract and display structure
echo "✅ Structure extracted successfully!"
echo ""
echo "Structure elements:"
STRUCTURE=$(echo "$RESPONSE" | jq -r '.response' | jq '.structure')
METADATA=$(echo "$RESPONSE" | jq -r '.response' | jq '.metadata')

echo "$STRUCTURE" | jq -r '.[] | "\(.position): [\(.type)] \(.text // (.items | join(", ")))"' 2>/dev/null || echo "$STRUCTURE" | jq '.'

echo ""
echo "Metadata:"
echo "$METADATA" | jq '.'

echo ""
echo "=========================================="
echo "Demo completed successfully!"
echo "=========================================="

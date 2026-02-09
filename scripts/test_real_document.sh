#!/bin/bash
# Real-world test for doc_structure and doc_topics nodes
# Tests with a realistic business document

set -e

API_URL="http://localhost:8000/api/v1/process"

echo "=========================================="
echo "Real-World Document Test"
echo "=========================================="
echo ""

# Realistic business document
DOC_TEXT="# Q4 2025 Financial Performance Report

## Executive Summary

Our company achieved exceptional growth in Q4 2025, with revenue increasing by 32% year-over-year. This document provides a comprehensive analysis of our financial performance.

## Key Achievements

The following milestones were reached during this quarter:

- Revenue growth of 32% compared to Q4 2024
- Successfully expanded into 5 new international markets
- Reduced operational costs by 18% through automation
- Launched 3 major product features ahead of schedule

Our customer satisfaction scores improved significantly, reaching 94% positive ratings.

## Financial Metrics

### Revenue Breakdown

Total revenue for Q4 reached \$12.5M, distributed across the following segments:

1. Enterprise sales: \$7.2M (58%)
2. SMB segment: \$3.1M (25%)
3. Partner channel: \$2.2M (17%)

### Cost Structure

> Our focus on operational efficiency resulted in substantial cost savings while maintaining service quality.

Operating expenses were reduced through strategic initiatives in automation and process optimization.

## Strategic Initiatives

### Market Expansion

We successfully entered new markets in:
- Southeast Asia
- Latin America
- Eastern Europe

Each region showed strong initial adoption rates.

### Product Development

Our engineering team delivered several critical features:

1. Advanced analytics dashboard
2. Real-time collaboration tools
3. Enhanced security protocols
4. Mobile app redesign

## Challenges and Risks

Despite strong performance, we identified several areas requiring attention:

- Supply chain disruptions in Q1 2026
- Increased competition in core markets
- Talent acquisition challenges

> Proactive risk management strategies are being implemented to address these concerns.

## Forward-Looking Statements

We remain optimistic about Q1 2026, with projected growth of 25-30%. Key focus areas include:

- Scaling customer success operations
- Accelerating product innovation
- Strengthening partnerships

## Conclusion

Q4 2025 demonstrated our ability to execute on strategic objectives while maintaining financial discipline. We are well-positioned for continued growth.

For questions, contact: finance@company.com"

echo "================================================"
echo "TEST 1: Document Structure Extraction"
echo "================================================"

PAYLOAD_STRUCTURE=$(cat <<EOF
{
  "message": "Extract document structure",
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

echo "Sending doc_structure request..."
RESPONSE_STRUCTURE=$(curl -s -X POST "$API_URL" \
  -H "Content-Type: application/json" \
  -d "$PAYLOAD_STRUCTURE" \
  --max-time 45)

# Check for errors
if echo "$RESPONSE_STRUCTURE" | jq -e '.error' > /dev/null 2>&1; then
  echo "❌ doc_structure Error:"
  echo "$RESPONSE_STRUCTURE" | jq '.error'
else
  echo "✅ doc_structure Success!"
  echo ""
  echo "Structure summary:"
  STRUCTURE=$(echo "$RESPONSE_STRUCTURE" | jq -r '.response' | jq '.structure')
  METADATA=$(echo "$RESPONSE_STRUCTURE" | jq -r '.response' | jq '.metadata')

  echo "Total elements: $(echo "$METADATA" | jq -r '.total_elements')"
  echo "Word count: $(echo "$METADATA" | jq -r '.word_count')"
  echo ""

  # Count by type
  echo "Element breakdown:"
  echo "  Headings: $(echo "$STRUCTURE" | jq '[.[] | select(.type=="heading")] | length')"
  echo "  Paragraphs: $(echo "$STRUCTURE" | jq '[.[] | select(.type=="paragraph")] | length')"
  echo "  Lists: $(echo "$STRUCTURE" | jq '[.[] | select(.type=="list")] | length')"
  echo "  Quotes: $(echo "$STRUCTURE" | jq '[.[] | select(.type=="quote")] | length')"
  echo ""

  # Show first 3 elements
  echo "First 3 structural elements:"
  echo "$STRUCTURE" | jq -r '.[0:3] | .[] | "\(.position): [\(.type)\(if .level then " L\(.level)" else "" end)] \(.text // (.items[0] // ""))"'
fi

echo ""
echo "================================================"
echo "TEST 2: Document Topics Detection"
echo "================================================"

PAYLOAD_TOPICS=$(cat <<EOF
{
  "message": "Detect important topics",
  "context": {
    "task": "doc_topics",
    "text": $(echo "$DOC_TEXT" | jq -Rs .),
    "mode": "fast",
    "language": "en",
    "topK": 7
  }
}
EOF
)

echo "Sending doc_topics request..."
RESPONSE_TOPICS=$(curl -s -X POST "$API_URL" \
  -H "Content-Type: application/json" \
  -d "$PAYLOAD_TOPICS" \
  --max-time 45)

# Check for errors
if echo "$RESPONSE_TOPICS" | jq -e '.error' > /dev/null 2>&1; then
  echo "❌ doc_topics Error:"
  echo "$RESPONSE_TOPICS" | jq '.error'
else
  echo "✅ doc_topics Success!"
  echo ""
  echo "Detected topics:"
  TOPICS=$(echo "$RESPONSE_TOPICS" | jq -r '.response' | jq '.topics')
  echo "$TOPICS" | jq -r '.[] | "  - \(.label) (score: \(.score))"'
fi

echo ""
echo "================================================"
echo "TEST 3: Observability Logs Check"
echo "================================================"
echo ""
echo "📊 Check server logs for these observability markers:"
echo "  - [doc_structure] START"
echo "  - [doc_structure] SUCCESS (duration=XXXms)"
echo "  - [doc_topics] START"
echo "  - [doc_topics] SUCCESS (duration=XXXms)"
echo ""
echo "✅ All tests completed!"
echo "================================================"

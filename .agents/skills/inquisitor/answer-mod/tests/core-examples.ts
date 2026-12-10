// scripts/fixtures/service/examples.json, the core's worked example of each
// command, for the fake core the tests run against. The mod's test runner
// gives a test no file access, so it is copied here; test_answer.py fails when the two differ.
export const EXAMPLES = {
  "open": {
    "request": {
      "command": "open",
      "session_id": "sess-1",
      "session_name": "Answers",
      "takeover": false
    },
    "response": {
      "version": 1,
      "ok": true,
      "status": "locked",
      "lock": {
        "session_id": "sess-0",
        "session_name": "Answers",
        "started": "2026-10-20T09:00:00Z",
        "refreshed": "2026-10-20T09:30:00Z"
      },
      "notices": []
    }
  },
  "refresh": {
    "request": {
      "command": "refresh",
      "session_id": "sess-1"
    },
    "response": {
      "version": 1,
      "ok": true,
      "held": true
    }
  },
  "close": {
    "request": {
      "command": "close",
      "session_id": "sess-1"
    },
    "response": {
      "version": 1,
      "ok": true
    }
  },
  "poll": {
    "request": {
      "command": "poll",
      "session_id": "sess-1"
    },
    "response": {
      "version": 1,
      "ok": true,
      "questions": [
        {
          "id": "gh:o/api:IC_kwDO1",
          "surface": "github",
          "asker": "agent",
          "asked_by": "api-bot[bot]",
          "asked_at": "2026-10-20T10:00:00Z",
          "url": "https://github.com/o/api/pull/12#issuecomment-1001",
          "text": "Should retries back off?",
          "concerns": "o/api",
          "related": "https://github.com/o/api/pull/3",
          "replies": [],
          "has_category": false,
          "new": true,
          "state": "open",
          "relay": "answers[bot]"
        }
      ],
      "judge": [
        {
          "message": "gh:o/api:IC_kwDO1",
          "turn": 1,
          "text": "Should retries back off?",
          "needs_place": false,
          "needs_place_sure": false,
          "places": [
            "o/api",
            "o/web",
            "o/lore"
          ],
          "defaults": [],
          "person_question": false
        }
      ],
      "notices": [],
      "rate_limited_until": null
    }
  },
  "poll.rate-limited": {
    "request": {
      "command": "poll",
      "session_id": "sess-1"
    },
    "response": {
      "version": 1,
      "ok": true,
      "questions": [
        {
          "id": "gh:o/web:IC_kwDO7",
          "surface": "github",
          "asker": "agent",
          "asked_by": "web-bot[bot]",
          "asked_at": "2026-10-20T09:00:00Z",
          "url": "https://github.com/o/web/pull/4#issuecomment-2001",
          "text": "Should I run the linter?\n\n1. Yes: CI runs it anyway\n2. No — skip it this once",
          "concerns": "o/web",
          "replies": [],
          "has_category": false,
          "new": false,
          "state": "set-aside",
          "relay": "answers[bot]",
          "suggested": {
            "filter": 3,
            "why": "The repository's CONTRIBUTING.md already says to run the linter."
          },
          "revision": {
            "text": "Should the linter run before each push?",
            "summary": "The person and Claude agreed the question is about pushes, not commits.",
            "options": [
              {
                "label": "Yes",
                "effect": "CI runs it anyway"
              },
              {
                "label": "No",
                "effect": "skip it this once"
              }
            ]
          }
        }
      ],
      "judge": [],
      "notices": [
        {
          "kind": "rate-limit",
          "text": "GitHub refused a poll for its rate limit: GitHub is not polled until 10:20 UTC."
        }
      ],
      "rate_limited_until": "2026-10-20T10:20:00Z"
    }
  },
  "poll.judge-resent": {
    "request": {
      "command": "poll",
      "session_id": "sess-1"
    },
    "response": {
      "version": 1,
      "ok": true,
      "questions": [],
      "judge": [
        {
          "message": "gh:o/api:IC_kwDO1",
          "turn": 2,
          "text": "Should retries back off?",
          "needs_place": false,
          "needs_place_sure": false,
          "places": [],
          "defaults": [],
          "hits": [],
          "person_question": false
        }
      ],
      "notices": [],
      "rate_limited_until": null
    }
  },
  "pending.list": {
    "request": {
      "command": "pending.list",
      "session_id": "sess-1"
    },
    "response": {
      "version": 1,
      "ok": true,
      "answers": [
        {
          "question": "dc:1:2",
          "text": "Yes, back off.",
          "why": "Discord refused the post: missing permission"
        }
      ]
    }
  },
  "setup.status": {
    "request": {
      "command": "setup.status",
      "session_id": "sess-1"
    },
    "response": {
      "version": 1,
      "ok": true,
      "complete": false,
      "config": {
        "github": {
          "relay": "answers",
          "subscriptions": [
            "o"
          ]
        }
      },
      "checks": [
        {
          "surface": "login",
          "name": "gh is logged in as the configured login",
          "ok": true
        },
        {
          "surface": "github",
          "channel": "o",
          "name": "relay can post",
          "ok": null,
          "fix": "Install the answers App on o's repositories."
        }
      ],
      "candidates": [
        {
          "surface": "github",
          "id": "o",
          "name": "o (organization)",
          "subscribed": true
        },
        {
          "surface": "linear",
          "id": "ENG",
          "name": "Engineering",
          "subscribed": false
        }
      ]
    }
  },
  "setup.save": {
    "request": {
      "command": "setup.save",
      "session_id": "sess-1",
      "login": "alice",
      "config": {
        "github": {
          "relay": "answers",
          "subscriptions": [
            "o"
          ]
        }
      }
    },
    "response": {
      "version": 1,
      "ok": true,
      "complete": true,
      "config": {
        "github": {
          "relay": "answers",
          "subscriptions": [
            "o"
          ]
        }
      },
      "checks": []
    }
  },
  "setup.guess-repos": {
    "request": {
      "command": "setup.guess-repos",
      "session_id": "sess-1",
      "surface": "linear",
      "channel": "ENG",
      "config": {
        "github": {
          "relay": "answers",
          "subscriptions": [
            "o/api"
          ]
        },
        "linear": {
          "relay": "eng-relay",
          "user": "maya@example.com",
          "subscriptions": [
            {
              "id": "ENG"
            }
          ]
        }
      }
    },
    "response": {
      "version": 1,
      "ok": true,
      "repos": [
        "o/api"
      ]
    }
  },
  "setup.create-lore": {
    "request": {
      "command": "setup.create-lore",
      "session_id": "sess-1",
      "repository": "o/lore",
      "path": "/home/a/lore",
      "serves": [
        "o"
      ]
    },
    "response": {
      "version": 1,
      "ok": true
    }
  },
  "judge.verdict": {
    "request": {
      "command": "judge.verdict",
      "session_id": "sess-1",
      "message": "gh:o/api:IC_kwDO1",
      "turn": 1,
      "fields": {
        "question": "yes",
        "category": "none"
      }
    },
    "response": {
      "version": 1,
      "ok": true,
      "accepted": true
    }
  },
  "judge.turn-end": {
    "request": {
      "command": "judge.turn-end",
      "session_id": "sess-1",
      "message": "gh:o/api:IC_kwDO1",
      "turn": 1
    },
    "response": {
      "version": 1,
      "ok": true,
      "next": {
        "message": "gh:o/api:IC_kwDO1",
        "turn": 2,
        "text": "Should retries back off?",
        "needs_place": false,
        "needs_place_sure": false,
        "places": [],
        "defaults": [],
        "hits": [],
        "person_question": false
      },
      "posted": [],
      "notices": []
    }
  },
  "judge.turn-end.posted": {
    "request": {
      "command": "judge.turn-end",
      "session_id": "sess-1",
      "message": "gh:o/api:IC_kwDO1",
      "turn": 2
    },
    "response": {
      "version": 1,
      "ok": true,
      "next": null,
      "posted": [
        {
          "question": "gh:o/api:IC_kwDO1",
          "url": "https://github.com/o/api/pull/12#issuecomment-1004",
          "text": "Recorded answer: Retries back off exponentially, capped at a minute.\n\nRecorded in: https://github.com/o/api/blob/main/docs/retries.md\n\nRe: https://github.com/o/api/pull/12#issuecomment-1001",
          "kind": "recorded"
        }
      ],
      "notices": []
    }
  },
  "discussion.append": {
    "request": {
      "command": "discussion.append",
      "session_id": "sess-1",
      "question": "gh:o/api:IC_kwDO1",
      "role": "person",
      "text": "What breaks if we don't?"
    },
    "response": {
      "version": 1,
      "ok": true
    }
  },
  "set-aside": {
    "request": {
      "command": "set-aside",
      "session_id": "sess-1",
      "question": "gh:o/web:IC_kwDO7"
    },
    "response": {
      "version": 1,
      "ok": true
    }
  },
  "pending.drop": {
    "request": {
      "command": "pending.drop",
      "session_id": "sess-1",
      "question": "gh:o/web:IC_kwDO7"
    },
    "response": {
      "version": 1,
      "ok": true
    }
  },
  "context": {
    "request": {
      "command": "context",
      "session_id": "sess-1",
      "question": "gh:o/api:IC_kwDO1"
    },
    "response": {
      "version": 1,
      "ok": true,
      "context": "<the question and its thread as quoted data, and the session's instructions>"
    }
  },
  "screen.set": {
    "request": {
      "command": "screen.set",
      "session_id": "sess-1",
      "question": "gh:o/api:IC_kwDO1"
    },
    "response": {
      "version": 1,
      "ok": true
    }
  },
  "preview": {
    "request": {
      "command": "preview",
      "session_id": "sess-1",
      "question": "gh:o/api:IC_kwDO1",
      "action": "answer",
      "text": "Yes, capped at a minute."
    },
    "response": {
      "version": 1,
      "ok": true,
      "id": "pv-1",
      "post": "User says: Yes, capped at a minute.\n\nRe: https://github.com/o/api/pull/12#issuecomment-1001",
      "record": {
        "place": "o/api",
        "visibility": "private"
      },
      "warnings": []
    }
  },
  "preview.revised": {
    "request": {
      "command": "preview",
      "session_id": "sess-1",
      "question": "gh:o/api:IC_kwDO1",
      "action": "answer",
      "text": "Yes.",
      "revision": {
        "text": "Should retries back off exponentially, capped at a minute?",
        "summary": "The discussion settled that the cap is what matters."
      }
    },
    "response": {
      "version": 1,
      "ok": true,
      "id": "pv-2",
      "post": "User says: Yes.\n\nRephrased question: Should retries back off exponentially, capped at a minute?\nDiscussion: The discussion settled that the cap is what matters.\n\nRe: https://github.com/o/api/pull/12#issuecomment-1001",
      "record": {
        "place": "o/api",
        "visibility": "private"
      },
      "warnings": []
    }
  },
  "preview.unasked": {
    "request": {
      "command": "preview",
      "session_id": "sess-1",
      "question": "gh:o/web:IC_kwDO7",
      "action": "decline",
      "reason": 2,
      "filter": 3,
      "unasked": true
    },
    "response": {
      "version": 1,
      "ok": true,
      "id": "pv-2",
      "post": null,
      "record": {
        "place": "o/web",
        "visibility": "public"
      },
      "warnings": []
    }
  },
  "post": {
    "request": {
      "command": "post",
      "session_id": "sess-1",
      "preview": "pv-1"
    },
    "response": {
      "version": 1,
      "ok": true,
      "status": "posted",
      "url": "https://github.com/o/api/pull/12#issuecomment-1003",
      "warnings": []
    }
  },
  "reopen": {
    "request": {
      "command": "reopen",
      "session_id": "sess-1",
      "question": "dc:1:2"
    },
    "response": {
      "version": 1,
      "ok": true
    }
  },
  "error": {
    "request": {
      "command": "poll",
      "session_id": "sess-0"
    },
    "response": {
      "version": 1,
      "ok": false,
      "error": "another session holds the lock",
      "lock_lost": true
    }
  }
} as const

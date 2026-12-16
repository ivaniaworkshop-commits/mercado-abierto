import { admit } from './admission.mjs';
import assert from 'node:assert/strict';
const cases=[
  [
    "valid",
    {
      "worker": "H01",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "1111111111111111111111111111111111111111",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        }
      ]
    },
    true
  ],
  [
    "wrong branch",
    {
      "worker": "H01",
      "branch": "main",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "1111111111111111111111111111111111111111",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        }
      ]
    },
    false
  ],
  [
    "wrong base",
    {
      "worker": "H01",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "2222222222222222222222222222222222222222",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "1111111111111111111111111111111111111111",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        }
      ]
    },
    false
  ],
  [
    "behind",
    {
      "worker": "H01",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 1,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "1111111111111111111111111111111111111111",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        }
      ]
    },
    false
  ],
  [
    "unpinned",
    {
      "worker": "H01",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "2222222222222222222222222222222222222222",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        }
      ]
    },
    false
  ],
  [
    "receipt-only verified",
    {
      "worker": "H01",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "2222222222222222222222222222222222222222",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        }
      ],
      "receipt_only_delta_verified": true
    },
    true
  ],
  [
    "truncated",
    {
      "worker": "H01",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "1111111111111111111111111111111111111111",
      "complete_compare": false,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        }
      ]
    },
    false
  ],
  [
    "shared",
    {
      "worker": "H01",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "1111111111111111111111111111111111111111",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        },
        {
          "filename": "source/app/main.py",
          "status": "added"
        }
      ]
    },
    false
  ],
  [
    "foreign",
    {
      "worker": "H01",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "1111111111111111111111111111111111111111",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        },
        {
          "filename": "source/app/rio_pey_codi/ama_h02_router.py",
          "status": "added"
        }
      ]
    },
    false
  ],
  [
    "rename escape",
    {
      "worker": "H01",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "1111111111111111111111111111111111111111",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/x",
          "previous_filename": "README.md",
          "status": "renamed"
        }
      ]
    },
    false
  ],
  [
    "missing handoff",
    {
      "worker": "H01",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "1111111111111111111111111111111111111111",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        }
      ]
    },
    false
  ],
  [
    "traversal",
    {
      "worker": "H01",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "1111111111111111111111111111111111111111",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/../h02/x",
          "status": "added"
        }
      ]
    },
    false
  ],
  [
    "unknown worker",
    {
      "worker": "H00",
      "branch": "ama/parallel-c-r001/h01",
      "merge_base_sha": "a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",
      "behind_by": 0,
      "head_sha": "1111111111111111111111111111111111111111",
      "handoff_head": "1111111111111111111111111111111111111111",
      "complete_compare": true,
      "files": [
        {
          "filename": "source/app/rio_pey_codi/ama_h01_router.py",
          "status": "added"
        },
        {
          "filename": "ama/parallel/r001/h01/HANDOFF.json",
          "status": "added"
        }
      ]
    },
    false
  ]
];
for(const [name,input,expected] of cases) assert.equal(admit(input).status==='STRUCTURAL_PASS_ONLY',expected,name);
console.log(`${cases.length}/${cases.length} PASS`);

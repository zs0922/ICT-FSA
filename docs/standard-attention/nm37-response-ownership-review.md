# NM37 response ownership fault boundary

The exact generated AXI4UserYanker was tested with Verilator assertions enabled. Run `bash prototypes/standard_attention/run_nm37_response_ownership.sh "$ELAB_RESULT"`. Results are archived under `evidence/nm37-response-ownership/`.

Normal reads/writes for all 20 negotiated IDs passed. Coordinated reset with an outstanding read and write, discarding the behavioral slave responses too, allowed fresh transactions afterward. This does not validate resetting only the master while HBM retains old transactions.

With an outstanding ID16 request, injecting an ID17 response triggered the generated assertion: read at UserYanker.scala:69, write at :98. Both expected subprocess aborts were checked independently; an arbitrary failure is not accepted.

**Correction to the earlier hypothesis:** generated UserYanker directly forwards response valid and ready. Its metadata ownership check is an assertion, not a hardware stall or recovery mechanism. Do not claim unexpected-ID faults are safely contained in deployed hardware from this test. A wrong ID matching another live owner's queue may not trip this assertion at all.

AXI-compliant responses are the normal operating contract. Unexpected-ID corruption remains outside the accepted recovery contract. Host timeout must poison the session, retain allocations, and require coordinated reset/reinitialization; timeout does not cancel outstanding traffic. This test adds no product RTL and does not close physical recovery or CDC acceptance.

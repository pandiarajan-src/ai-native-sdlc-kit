# Contract tests

Use them when two sides are released separately: an API and its callers, or a sender and a receiver of events.

## Find the contract

In this order: an OpenAPI, AsyncAPI, GraphQL or protobuf file, the contract in `architecture.md`, the example in `design.md`, the code of the callers in reach. No contract at all is itself a problem for the report.

## If we provide the interface

1. Check the running service against its description: status codes, fields, types, required or not, and errors as well as good answers.
2. Compare the new description with the last released one. These changes **break callers**:

| Breaks | Usually safe |
| --- | --- |
| Remove or rename a field or an endpoint | Add an optional field to the answer |
| Add a required input | Add an optional input |
| Change a type, a format or a meaning | Add an endpoint |
| Accept fewer values, or return new values in a fixed list | Accept more values |
| Another status code for the same case | |

3. A breaking change needs a new version or a time when both work. Without a plan for it, the result is `failed`.

## If we call the interface

1. Write down only what we really use: these calls, these fields, these errors.
2. Test our code against a double that follows the contract, and test the double against the contract. A double that nobody compares becomes a lie.
3. Test what we do with an unknown extra field, a missing optional field, an error, and an answer that never comes.

## Events and files

Also test the same message twice, messages in the wrong order, and an old message read by the new code.

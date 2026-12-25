# Load tests

Answer a question with a number: "Does the list open within 2 seconds for 95 of 100 calls, with 50 users and 5,000 invoices?"

## 1. Write the question down first

| Part | Example | If it is missing |
| --- | --- | --- |
| Target | 95% below 2 s, errors below 1% | Take it from the `NFR`, or propose one as an assumption |
| Load | 50 users, 10 calls per second at the busiest hour | Take it from logs or numbers of users, and show the calculation |
| Data | 5,000 open invoices, 200,000 old ones | As much as in a year from now |
| Place | Test environment, same size as production | A smaller machine gives a comparison, not a verdict |

## 2. Start small

1. One user, a few calls: does the script check the **answer** and not only the time? A fast error page looks great in a load test.
2. One user, full data: already too slow? Then stop. This is a missing index or a query per row, and not a question of load.

## 3. Choose the shape

| Shape | Question it answers |
| --- | --- |
| **Load:** expected peak, 10 minutes or longer | Do we meet the target? |
| **Stress:** rising until it breaks | Where is the limit, and does it recover? |
| **Spike:** sudden jump and back | What happens when everybody comes at 9:00? |
| **Soak:** normal load for hours | Does something grow: memory, connections, files? |

Start with load. Take the others only when a requirement or a risk asks for them.

## 4. Measure honestly

- Warm up first, and leave that time out.
- Report the 50th, 95th and 99th percentile and the share of errors. An average hides the slow calls.
- Let new calls arrive at a **fixed rate**. If each simulated user waits for the answer before calling again, a slow server gets less load and looks better than it is.
- Watch the load generator too. If its processor is full, you measured the generator.
- Run it three times. If the results differ widely, find out why before you report one.
- Save the script in the repository, with the limits as pass or fail.

**Tool:** the one the repository has. If there is none, propose k6, Locust or JMeter and ask. For a single function or query, a small timing script with many repetitions is enough.

## 5. When it is too slow

Find the place, not the fix: compare one slow call with the time of each query and outside call. Give the developer the steps, the numbers and the place. After the fix, run exactly the same test again and report before and after.

## 6. Limits

Only against a machine meant for it, and tell the people who share it. Agree on a stop: for example more than 5% errors for one minute. Outside services such as payment or mail are replaced by doubles, because a load test must not send 10,000 mails.

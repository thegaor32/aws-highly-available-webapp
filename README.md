# Highly Available Web App on AWS (Well-Architected Lab)

A 3-tier web app built across two Availability Zones in `us-east-1`, then tested by breaking it on purpose.
I built it in the AWS console, step by step, then ran failure, scaling, latency and cost tests against it. Every number below was measured on that build.

## Architecture

```
Users ──HTTPS──> CloudFront (edge cache, free TLS)
                    │ HTTP
                    v
        Application Load Balancer  (public subnets, AZ a + b)
                    │ only from ALB security group
                    v
        Auto Scaling group, 2-4 x t3.micro  (private subnets, AZ a + b)
        Flask app, IMDSv2 only, IAM role reads one secret
                    │ only from app security group, port 3306
                    v
        RDS MySQL 8.4, Multi-AZ  (private subnets, standby in 2nd AZ)
        password managed by AWS in Secrets Manager
```

- **VPC** 10.0.0.0/16, public and private subnet in each of 2 AZs, 1 NAT gateway (cost trade-off: one AZ).
- **Security group chain:** internet -> ALB (80) -> app (80 from ALB only) -> DB (3306 from app only).
- **No SSH, no keys:** servers have no key pair; access is via SSM Session Manager.
- **Auto Scaling:** target tracking on average CPU 50%, ELB health checks.
- **CloudFront:** redirect HTTP->HTTPS, GET/HEAD only, `UseOriginCacheControlHeaders` so only what the app marks cacheable (`/static/info`, 5 min) is cached; the live page and visit counter are never cached.

## Results (measured Nov 28 2026)

| Test | What I did | Result |
|---|---|---|
| A. Server failure | Terminated 1 of 2 instances while polling the site twice a second | Longest outage **4.1 s**; 14 of 603 requests failed (2.3%); replacement **healthy in 2 min 6 s**, no human action |
| B. Database failover | RDS reboot with failover (primary moved us-east-1b -> us-east-1a) | Database unavailable **12.6 s**; site stayed up (3 of 197 requests failed, 1.5%) |
| C. Auto scaling | 25 concurrent users on a CPU-heavy endpoint | Alarm 55 s after policy existed; **2 -> 4 instances**, all healthy within ~2.5 min; throughput **39.5 -> 77.5 req/s**; p95 **0.81 s -> 0.36 s**; 0 errors |
| D. CDN | 30 requests each, from Houston | ALB direct median **103 ms** (p95 123); CloudFront median **65 ms** (p95 74), 30/30 cache hits, **1.6x faster** |

| E. Cost (AWS Pricing Calculator, us-east-1, on-demand) | Priced the running architecture | **$95.22/month** (~$0.13/hr): NAT gateway $32.89, RDS Multi-AZ $29.42, 2x EC2 t3.micro + 8 GB gp3 $16.46, ALB $16.45, CloudFront $0 (Free plan). Multi-AZ vs Single-AZ database: **$29.42 vs $14.71 (+$14.71/month)** |

**Cost trade-offs:** Multi-AZ doubles the database cost (+$14.71/month) in exchange for a 12.6 s automatic failover. The single NAT gateway is the largest line item (35%); a second NAT for full AZ independence would add about $33/month. A 1-year or 3-year Savings Plan would cut the EC2 line roughly in half for a steady workload.

**Lesson learned:** the first load test did not scale because the console wizard defaults to "No scaling policies". I spotted it because CloudWatch showed zero alarms, added a target tracking policy, and scaling started within a minute.

## Files

| File | What it is |
|---|---|
| `app/user-data.sh` | Startup script pasted into the launch template: installs the Flask app on each server. It reads the DB password from Secrets Manager at runtime (the file only has placeholders). |
| `scripts/monitor.py` | Tests A and B: polls the site twice a second and reports every outage and its length |
| `scripts/loadtest.py` | Test C: simulates 25 concurrent users and reports requests/sec, p50 and p95 latency |
| `scripts/latency.py` | Test D: times 30 requests to the ALB and to CloudFront and compares them |

The environment was torn down after testing to avoid ongoing cost.

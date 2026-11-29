FROM alpine:3.20

LABEL org.opencontainers.image.title="chaoslab-fault-agent" \
      org.opencontainers.image.description="Fault injection agent for ChaosLab Kubernetes resilience experiments"

RUN apk add --no-cache bash curl iproute2 iproute2-tc stress-ng

# Runs as root intentionally: `tc` (netem traffic control) requires root
# alongside the NET_ADMIN capability to manipulate kernel qdiscs.
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]

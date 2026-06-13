# syntax=docker/dockerfile:1.7

FROM maven:3.9.11-eclipse-temurin-11 AS build

WORKDIR /app

COPY pom.xml ./

RUN --mount=type=cache,target=/root/.m2 \
    mvn -B dependency:go-offline

COPY src ./src

RUN --mount=type=cache,target=/root/.m2 \
    mvn -B clean package -DskipTests

FROM eclipse-temurin:11-jre-jammy AS runtime

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system appuser \
    && useradd --system --gid appuser --create-home --home-dir /app appuser \
    && chown -R appuser:appuser /app

COPY --from=build --chown=appuser:appuser /app/target/quarkus-app/lib/ ./lib/
COPY --from=build --chown=appuser:appuser /app/target/quarkus-app/*.jar ./
COPY --from=build --chown=appuser:appuser /app/target/quarkus-app/app/ ./app/
COPY --from=build --chown=appuser:appuser /app/target/quarkus-app/quarkus/ ./quarkus/

USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8080/q/health || exit 1

ENTRYPOINT ["java", "-Dquarkus.http.host=0.0.0.0", "-jar", "quarkus-run.jar"]

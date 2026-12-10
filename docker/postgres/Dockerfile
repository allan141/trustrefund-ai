ARG POSTGRES_IMAGE=postgres:16.16-alpine3.25@sha256:8b1bbf3ac5d470303d7527c747efb286ceda32b3eded14a0af0f5be860c1f8c6
ARG GO_BUILDER_IMAGE=golang:1.26.12-alpine3.25@sha256:e48d0fb2a2d1aa6959b08cc4424ac6ec0f166af3812b6beec13b56dfc401c674
ARG GOSU_COMMIT=29b939aa5bd4dc588af765b8248f6e39150d2565

FROM ${GO_BUILDER_IMAGE} AS gosu_builder
ARG GOSU_COMMIT
RUN apk add --no-cache git \
    && git init /src \
    && git -C /src fetch --depth=1 https://github.com/tianon/gosu.git "${GOSU_COMMIT}" \
    && git -C /src checkout --detach FETCH_HEAD
WORKDIR /src
ENV CGO_ENABLED=0
RUN go mod download \
    && go mod verify \
    && mkdir -p /out \
    && go build -trimpath -buildvcs=false -o /out/gosu . \
    && /out/gosu --version \
    && /out/gosu nobody true

FROM ${POSTGRES_IMAGE}
COPY --from=gosu_builder /out/gosu /usr/local/bin/gosu
COPY --from=gosu_builder /src/LICENSE /usr/share/licenses/gosu/LICENSE
RUN chmod 0755 /usr/local/bin/gosu \
    && gosu --version \
    && gosu nobody true

ARG DOCLING_IMAGE=ghcr.io/docling-project/docling-serve-cpu:latest

FROM ${DOCLING_IMAGE}

USER root

RUN HF_HUB_DISABLE_XET=1 docling-tools models download-hf-repo ibm-granite/granite-docling-258M \
    --output-dir /opt/app-root/src/.cache/docling/models \
    && chown -R 1001:0 /opt/app-root/src/.cache/docling/models

USER 1001

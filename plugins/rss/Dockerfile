FROM ruby:3.4-alpine

RUN apk upgrade --no-cache \
    && apk add --no-cache --virtual .build-deps build-base \
    && gem install --no-document transmission-rss --version 1.2.3 \
    && apk del .build-deps

ENV TRANSMISSION_DOWNLOAD_DIR=/data/completed
COPY start.rb /etc/transmission-rss/start.rb
CMD ["ruby", "/etc/transmission-rss/start.rb"]

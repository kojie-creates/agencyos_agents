#!/bin/bash
set -e

rabbitmq-plugins enable rabbitmq_management
rabbitmqctl add_vhost /agencyos
rabbitmqctl add_user agencyos 'AgencyOS@123'
rabbitmqctl set_permissions -p /agencyos agencyos '.* .* .#'
rabbitmqctl set_user_tags agencyos pika

echo "RabbitMQ setup complete"

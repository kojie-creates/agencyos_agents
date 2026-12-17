#!/bin/bash
set -e

echo "Creating RabbitMQ vhost 'agencyos'..."

# Create vhost only if it doesn't exist (idempotent)
if rabbitmqctl list_vhosts | grep -q "^agencyos$"; then
    echo "✓ Vhost 'agencyos' already exists"
else
    rabbitmqctl add_vhost agencyos
    echo "✓ Created vhost 'agencyos'"
fi

# Grant permissions for admin user on all queues/exchanges in 'agencyos' vhost
rabbitmqctl grant_privilege isig_admin.* agencyos write read configure manage

echo "✓ RabbitMQ vhost 'agencyos' configured successfully"

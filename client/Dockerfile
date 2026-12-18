FROM nginx:alpine

# Copy production build from React app
COPY build/ /usr/share/nginx/html/

# Generate nginx.conf with reverse proxy setup for Supabase and API routes
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Expose port 80
EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]

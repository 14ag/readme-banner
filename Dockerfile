# server
FROM ubuntu
WORKDIR /app
ENV PATH="/venv/bin:$PATH"
COPY . .
RUN pip install -r requirements.txt
EXPOSE 8000
ENTRYPOINT ["fastapi"]
CMD ["dev","index.py"]

import json
import os
import boto3
from datetime import datetime, timedelta

TABLE_NAME = os.environ.get("TABLE_NAME")
ARCHIVE_BUCKET = os.environ.get("ARCHIVE_BUCKET")

dynamodb = boto3.resource("dynamodb")
s3 = boto3.client("s3")
comprehend = boto3.client("comprehend") # Ініціалізація поза handler

table = dynamodb.Table(TABLE_NAME)

def handler(event, context):
    try:
        # Обробка тригера від EventBridge
        if event.get("source") == "aws.events":
            return perform_archival()

        # Обробка HTTP-запитів від API Gateway
        req_context = event.get("requestContext", {})
        http_method = req_context.get("http", {}).get("method") or req_context.get("httpMethod") or "GET"
        raw_path = event.get("rawPath", event.get("path", ""))

        if http_method == "GET" and "archive/stats" in raw_path:
            stats = table.get_item(Key={"id": "ARCHIVE_STATS"}).get("Item", {"archived": 0})
            return {"statusCode": 200, "body": json.dumps({"archived": int(stats.get("archived", 0))})}

        # НОВИЙ ЕНДПОІНТ: Аналіз тональності
        if http_method == "GET" and "/analysis" in raw_path:
            parts = raw_path.split("/")
            record_id = parts[2] if len(parts) > 2 else None
            
            if record_id:
                resp = table.get_item(Key={"id": record_id})
                item = resp.get("Item")
                if item and "data" in item:
                    ai_resp = comprehend.detect_sentiment(Text=item["data"], LanguageCode='en')
                    return {
                        "statusCode": 200, 
                        "body": json.dumps({
                            "id": record_id, 
                            "sentiment": ai_resp['Sentiment'], 
                            "scores": ai_resp['SentimentScore']
                        })
                    }
                return {"statusCode": 404, "body": json.dumps({"message": "Not found"})}

        if http_method == "POST" and "records" in raw_path:
            body = json.loads(event.get("body", "{}"))
            item = {
                "id": f"rec-{int(datetime.now().timestamp())}", 
                "data": body.get("data", "Хмарні технології AWS - це чудово!"),
                "created_at": (datetime.now() - timedelta(days=31)).isoformat()
            }
            table.put_item(Item=item)
            return {"statusCode": 201, "body": json.dumps({"message": "Created", "item": item})}

        return {"statusCode": 404, "body": json.dumps({"message": "Not Found"})}

    except Exception as e:
        return {"statusCode": 500, "body": json.dumps({"error": str(e)})}

def perform_archival():
    """Фонова архівація з інтеграцією Amazon Comprehend та S3 Metadata"""
    threshold = (datetime.now() - timedelta(days=30)).isoformat()
    items = table.scan().get("Items", [])
    to_archive = [i for i in items if i.get("id") != "ARCHIVE_STATS" and i.get("created_at", "") < threshold]
    
    if to_archive:
        # Словник для підрахунку загальної статистики тональностей архіву
        sentiment_stats = {"POSITIVE": 0, "NEGATIVE": 0, "NEUTRAL": 0, "MIXED": 0}

        for item in to_archive:
            if "data" in item:
                try:
                    sentiment = comprehend.detect_sentiment(Text=item["data"], LanguageCode='en')
                    # Додаємо результат у сам файл (опціонально)
                    item["ai_sentiment"] = sentiment["Sentiment"]
                    
                    # Оновлюємо лічильник для S3 Метаданих
                    detected_sentiment = sentiment["Sentiment"]
                    if detected_sentiment in sentiment_stats:
                        sentiment_stats[detected_sentiment] += 1
                        
                except Exception as e:
                    item["ai_error"] = str(e)

        # Виводимо в консоль для дебагу, щоб побачити це в CloudWatch
        print(f"Статистика перед збереженням: {sentiment_stats}")

        # Формуємо словник для метаданих S3 (ВИКОРИСТОВУЄМО ДЕФІСИ ЗАМІСТЬ ПІДКРЕСЛЕНЬ)
        s3_custom_metadata = {
            "total-records": str(len(to_archive)),
            "positive-count": str(sentiment_stats["POSITIVE"]),
            "negative-count": str(sentiment_stats["NEGATIVE"]),
            "neutral-count": str(sentiment_stats["NEUTRAL"]),
            "mixed-count": str(sentiment_stats["MIXED"])
        }

        archive_key = f"archive-{datetime.now().timestamp()}.json"
        
        # Зберігаємо файл у S3
        s3.put_object(
            Bucket=ARCHIVE_BUCKET, 
            Key=archive_key, 
            Body=json.dumps(to_archive),
            Metadata=s3_custom_metadata
        )
        
        # Видалення заархівованих записів з DynamoDB
        with table.batch_writer() as batch:
            for item in to_archive: 
                batch.delete_item(Key={"id": item["id"]})
                
        table.update_item(
            Key={"id": "ARCHIVE_STATS"}, 
            UpdateExpression="ADD archived :inc", 
            ExpressionAttributeValues={":inc": len(to_archive)}
        )
    
    return {"archived_count": len(to_archive)}
    return {"archived_count": len(to_archive)}
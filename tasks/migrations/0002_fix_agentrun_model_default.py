from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('tasks', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='agentrun',
            name='model',
            field=models.CharField(default='openai/gpt-oss-120b', max_length=100),
        ),
    ]
